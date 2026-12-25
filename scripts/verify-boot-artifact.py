#!/usr/bin/env python3
"""Verify a downloaded linux-images-27 artifact against its own receipts.

Checks the Android boot v4 header, the gzip kernel field, the appended DTB, the
BootShim + UEFI FD + embedded UNXNFAT1 payload layout (including the BootShim
text_offset that loads the FD), the payload FAT32 tree, and every hash in
boot.json and package.manifest.json.
"""
import argparse
import hashlib
import json
import struct
import tomllib
import zlib
from pathlib import Path

PAGE = 4096
HEADER_V4 = 1584


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fileset_kernel_subtypes(data):
    """Return the fileset header and com.apple.kernel member cpusubtypes."""
    magic, cputype, subtype, filetype, ncmds, sizeofcmds = struct.unpack_from('<6I', data, 0)
    assert (magic, cputype, filetype) == (0xfeedfacf, 0x100000C, 12), 'kernel.macho is not an arm64e MH_FILESET'
    assert 32 + sizeofcmds <= len(data), 'fileset load commands exceed the image'
    offset = 32
    member = None
    for _ in range(ncmds):
        command, length = struct.unpack_from('<II', data, offset)
        assert length >= 8 and length % 8 == 0 and offset + length <= 32 + sizeofcmds, 'bad fileset load command'
        if command == 0x80000035:
            name = struct.unpack_from('<I', data, offset + 24)[0]
            assert 32 <= name < length, 'fileset entry name outside its command'
            end = data.index(b'\0', offset + name)
            if data[offset + name:end] == b'com.apple.kernel':
                member = struct.unpack_from('<Q', data, offset + 16)[0]
                member_magic, member_cpu, member_subtype, member_filetype = struct.unpack_from('<4I', data, member)
                assert (member_magic, member_cpu, member_filetype) == (0xfeedfacf, 0x100000C, 2), \
                    'com.apple.kernel is not an arm64e MH_EXECUTE'
                return subtype, member_subtype
        offset += length
    raise AssertionError('com.apple.kernel fileset entry missing')


def read_fat32(path):
    data = path.read_bytes()
    assert struct.unpack_from('<H', data, 11)[0] == 512, 'FAT bytes per sector'
    sectors_per_cluster = data[13]
    reserved = struct.unpack_from('<H', data, 14)[0]
    fats = data[16]
    total_sectors = struct.unpack_from('<I', data, 32)[0]
    fat_sectors = struct.unpack_from('<I', data, 36)[0]
    root_cluster = struct.unpack_from('<I', data, 44)[0]
    assert data[82:90] == b'FAT32   ', 'not FAT32'
    assert total_sectors * 512 == len(data), 'FAT total sector count disagrees with image size'
    fat_offset = reserved * 512
    data_offset = (reserved + fats * fat_sectors) * 512

    def cluster_number(entry):
        return struct.unpack_from('<H', entry, 26)[0] | (struct.unpack_from('<H', entry, 20)[0] << 16)

    def next_cluster(cluster):
        return struct.unpack_from('<I', data, fat_offset + cluster * 4)[0] & 0x0fffffff

    def cluster_bytes(cluster):
        begin = data_offset + (cluster - 2) * sectors_per_cluster * 512
        return data[begin:begin + sectors_per_cluster * 512]

    def read_chain(cluster):
        chunks = []
        seen = set()
        while 2 <= cluster < 0x0ffffff8 and cluster not in seen:
            seen.add(cluster)
            chunks.append(cluster_bytes(cluster))
            cluster = next_cluster(cluster)
        return b''.join(chunks)

    def entries(raw):
        result = []
        lfn = []
        for offset in range(0, len(raw), 32):
            entry = raw[offset:offset + 32]
            if not entry or entry[0] == 0:
                break
            if entry[0] == 0xe5:
                lfn = []
                continue
            attribute = entry[11]
            if attribute == 0x0f:
                part = entry[1:11] + entry[14:26] + entry[28:32]
                lfn.append(part.decode('utf-16le', 'ignore').split('\x00')[0])
                continue
            if attribute & 0x08:
                lfn = []
                continue
            short = entry[0:8].decode('ascii', 'ignore').rstrip()
            extension = entry[8:11].decode('ascii', 'ignore').rstrip()
            if extension:
                short += '.' + extension
            name = ''.join(reversed(lfn)) if lfn else short
            result.append((name, attribute, cluster_number(entry), struct.unpack_from('<I', entry, 28)[0]))
            lfn = []
        return result

    files = {}

    def walk(cluster, prefix):
        for name, attribute, child, size in entries(read_chain(cluster)):
            if name in ('.', '..'):
                continue
            full = prefix + '/' + name
            if attribute & 0x10:
                walk(child, full)
            else:
                files[full] = (child, size)

    walk(root_cluster, '')
    return data, files, read_chain


def adt_property(data, name):
    """Return the value of one 32-byte-named Apple device tree property."""
    name = name.encode()
    for offset in range(0, len(data) - 36 + 1, 4):
        if data[offset:offset + 32].split(b'\0', 1)[0] == name:
            length = struct.unpack_from('<I', data, offset + 32)[0]
            assert offset + 36 + length <= len(data), f'ADT property {name!r} exceeds the tree'
            return data[offset + 36:offset + 36 + length]
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifacts', type=Path, help='directory containing boot/, kernel/, payload/ and package.manifest.json')
    parser.add_argument('--board', type=Path, default=Path(__file__).resolve().parent.parent / 'board.toml')
    parser.add_argument('--fd-size', type=lambda value: int(value, 0), default=0x200000)
    parser.add_argument('--fd-base', type=lambda value: int(value, 0), default=0x44000000,
                        help='expected BootShim text_offset / UEFI FD load address')
    args = parser.parse_args()
    root = args.artifacts
    board = tomllib.loads(args.board.read_text())

    boot_path = root / 'boot/boot.img'
    kernel_path = root / 'kernel/kernel.macho'
    payload_path = root / 'payload/payload.img'
    boot = json.loads((root / 'boot/boot.json').read_text())
    manifest = json.loads((root / 'package.manifest.json').read_text())
    kernel_record = json.loads((root / 'kernel/kernel.json').read_text())

    data = boot_path.read_bytes()
    assert data[:8] == b'ANDROID!', 'bad boot magic'
    kernel_size, ramdisk_size, _os_version, header_size = struct.unpack_from('<4I', data, 8)
    header_version = struct.unpack_from('<I', data, 40)[0]
    signature_size = struct.unpack_from('<I', data, 44 + 1536)[0]
    cmdline = data[44:44 + 1536].split(b'\0', 1)[0]
    assert header_version == 4 and header_size == HEADER_V4, 'unexpected boot header version/size'
    assert ramdisk_size == 0, 'v4 image should leave the ramdisk slot empty'
    assert len(data) % PAGE == 0, 'boot image is not page aligned'
    assert len(data) <= board['bootimg']['max_image_bytes'], 'boot image exceeds board limit'

    field = data[PAGE:PAGE + kernel_size]
    assert len(field) == kernel_size
    assert sha256(field) == boot['kernel_sha256'], 'boot.json kernel_sha256 mismatch'
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
    combined = inflater.decompress(field) + inflater.flush()
    tree = inflater.unused_data
    assert tree[:4] == b'\xd0\x0d\xfe\xed' and struct.unpack_from('>I', tree, 4)[0] == len(tree), 'bad appended DTB'
    assert sha256(tree) == boot['dtb_sha256'], 'boot.json dtb_sha256 mismatch'
    assert struct.unpack_from('<Q', combined, 0x10)[0] == len(combined), 'ARM64 image_size not updated for embedded payload'
    assert struct.unpack_from('<Q', combined, 0x08)[0] == args.fd_base, 'ARM64 text_offset does not equal FD_BASE'
    assert combined[56:60] == b'ARM\x64', 'BootShim ARM64 header missing'
    assert len(combined) <= args.fd_base - 0x40000000, 'BootShim image reaches the relocated UEFI FD'

    shim_bytes = boot['shim_bytes']
    payload_at = combined.find(b'UNXNFAT1', shim_bytes)
    assert payload_at == shim_bytes + args.fd_size, 'embedded payload does not follow BootShim + FD'
    fd = combined[shim_bytes:payload_at]
    assert sha256(fd) == boot['fd_sha256'] == boot['selected_fd_sha256'], 'FD hash mismatch'
    encoded_payload = combined[payload_at:]
    assert encoded_payload[:8] == b'UNXNFAT1', 'embedded payload magic missing'
    assert len(encoded_payload) <= board['bootimg']['image']['ramdisk_max_bytes'], 'encoded payload exceeds board limit'
    payload_size = payload_path.stat().st_size
    assert boot['ramdisk_decoded_bytes'] == payload_size, 'decoded payload size disagrees with payload.img'

    assert boot['image_bytes'] == len(data) and boot['image_sha256'] == sha256(data), 'boot.json image identity mismatch'
    assert boot['hardware_tested'] is False, 'receipt claims hardware testing'
    assert kernel_record['page_size'] == board['arch']['page_size'] == 16384, 'kernel page size mismatch'
    kernel_data = kernel_path.read_bytes()
    assert kernel_record['candidate_sha256'] == sha256(kernel_data), 'kernel.macho hash mismatch'
    assert kernel_record['mapping_complete'] is False and kernel_record['loadable'] is False, 'prelink record overstates completeness'
    corecrypto_missing = kernel_record['missing'].get('com.apple.kec.corecrypto', {})
    assert '0xfffffff007e00ad8' not in corecrypto_missing, \
        'corecrypto kprintf target 0xfffffff007e00ad8 is still unmapped'
    fileset_subtype, member_subtype = fileset_kernel_subtypes(kernel_data)
    assert fileset_subtype == member_subtype, (
        f'fileset/native kernel cpusubtype mismatch: {fileset_subtype:#x} vs {member_subtype:#x}; '
        'DarwinBoot would return Load Error')
    assert b'REALME NEO7 XNU boot (UniXNU ramoops)' in kernel_data, \
        'XNU ramoops console writer missing from the kernel'

    for name, path in (('boot.img', boot_path), ('kernel.macho', kernel_path), ('payload.img', payload_path)):
        output = manifest['outputs'][name]
        raw = path.read_bytes()
        assert output['bytes'] == len(raw) and output['sha256'] == sha256(raw), f'manifest {name} mismatch'

    fat, files, read_chain = read_fat32(payload_path)
    assert fat[71:82] == b'UNIXNU     ', 'payload volume label'
    expected = {
        '/EFI/UniXNU/Payloads/kernel.macho': sha256(kernel_path.read_bytes()),
        '/EFI/UniXNU/Payloads/kernel.macho.trustcache': manifest['runtime']['inputs']['trust_cache'],
        '/EFI/UniXNU/Payloads/scratch-data.img': manifest['runtime']['inputs']['data_ramdisk'],
    }
    for name, digest in expected.items():
        assert name in files, f'missing payload file {name}'
        cluster, size = files[name]
        assert size <= len(read_chain(cluster)), f'size exceeds allocation for {name}'
        assert sha256(read_chain(cluster)[:size]) == digest, f'payload hash mismatch for {name}'
    assert '/EFI/UniXNU/Payloads/kernel.macho.adt' in files
    android_name = '/EFI/UniXNU/Payloads/android.kernel'
    assert android_name in files, 'payload android kernel missing'
    android_cluster, android_size = files[android_name]
    android_kernel = read_chain(android_cluster)[:android_size]
    assert sha256(android_kernel) == board['payload']['android_kernel_sha256'], 'Android kernel hash mismatch'
    assert android_kernel[56:60] == b'ARM\x64', 'Android kernel is not an arm64 Image'
    assert struct.unpack_from('<Q', android_kernel, 8)[0] == 0, 'Android Image wants a nonzero text_offset'
    android_image_size = struct.unpack_from('<Q', android_kernel, 16)[0]
    assert android_size <= android_image_size <= 0x02400000, 'Android Image does not fit the staging window'
    adt_cluster, adt_size = files['/EFI/UniXNU/Payloads/kernel.macho.adt']
    adt = read_chain(adt_cluster)[:adt_size]
    packed = adt_property(adt, 'PackedRAMDisk')
    assert packed == bytes(16), 'ADT does not reserve a PackedRAMDisk hand-off'
    assert adt_property(adt, 'RAMDisk') is None, 'ADT still reserves a dense RAMDisk'
    config = read_chain(files['/EFI/UniXNU/unixnu.toml'][0])[:files['/EFI/UniXNU/unixnu.toml'][1]].decode()
    assert 'args = "-v serial=3 debug=0x14e -enable_kprintf_spam ramoops=0x480f0000 ramoops_size=0x80000"' in config \
        and 'timeout = 3' in config, \
        'payload boot config mismatch'
    assert 'type = "efi"' in config and f'path = "{board["payload"]["android_entry"]}"' in config, 'Android menu entry missing'
    assert f'path = "{board["payload"]["log_entry"]}"' in config, 'log menu entry missing'
    assert b'-v serial=3' not in cmdline or cmdline.rstrip(b'\0') == b'-v serial=3', 'unexpected boot header command line'

    print('boot.img:', len(data), 'bytes,', sha256(data))
    print('  v4 header', header_size, 'bytes; kernel field', kernel_size, 'bytes; ramdisk slot', ramdisk_size, 'bytes')
    print('  combined', len(combined), '= shim', shim_bytes, '+ FD', len(fd), '+ encoded payload', len(encoded_payload))
    print('  BootShim text_offset', hex(args.fd_base), '; payload', hex(0x40000000 + shim_bytes + len(fd)),
          '..', hex(0x40000000 + len(combined)))
    print('  DTB', len(tree), 'bytes,', sha256(tree))
    print('payload.img:', payload_size, 'bytes,', sha256(fat))
    print('kernel.macho:', kernel_path.stat().st_size, 'bytes,', sha256(kernel_path.read_bytes()))
    print('  fileset/kernel cpusubtype', hex(fileset_subtype), hex(member_subtype))
    print('  Android Image', android_size, 'bytes, Image size', android_image_size, ',', sha256(android_kernel))
    print('  ADT PackedRAMDisk reserved; XNU console -> ramoops pmsg 0x480f0000; Android menu entry uses', board['payload']['android_entry'])
    print('  page_size', kernel_record['page_size'], 'missing sites', sum(sum(v.values()) for v in kernel_record['missing'].values()), 'stubbed sites', sum(sum(v.values()) for v in kernel_record['stubbed'].values()))
    print('  unresolved targets', [(owner, address) for owner, targets in kernel_record['missing'].items() for address in targets])
    print('  corecrypto missing targets', corecrypto_missing)
    print('OK')


if __name__ == '__main__':
    main()
