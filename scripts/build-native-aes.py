#!/usr/bin/env python3
"""Compile the realme Neo7 software IOAESAccelerator driver against the kernel ABI.

Reads the compile record that the XNU build left for iokit/IOPlatformExpert.cpp,
swaps in drivers/NativeAES/NativeAES27.cpp and NativeAESProbe27.cpp, binds the
original IOCryptoAcceleratorFamily methods and vtable from the measured 24B156
class layout (configs/software-aes-24B156.json, ported from the dting 24B156
bring-up), defers the C++ metaclass constructor, and writes
build/native-aes/libNativeAES.a (force-loaded by realme-neo7_defconfig).
"""
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from kernel_target import TRIPLE, check_object  # noqa: E402

# The assembled tree copies the device repository scripts; read the driver from
# the device repository when the kernel build exports UNIXNU_DEVICE.
DEVICE = Path(os.environ.get('UNIXNU_DEVICE') or ROOT).resolve()
CRYPTO = DEVICE / 'drivers/NativeAES'
ABI = DEVICE / 'configs/software-aes-24B156.json'
SOURCES = (CRYPTO / 'NativeAES27.cpp', CRYPTO / 'NativeAESProbe27.cpp')
RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
OUT = ROOT / 'build/native-aes'

for source in SOURCES:
    if not source.is_file():
        raise SystemExit(f'NativeAES source missing: {source}')
if not ABI.is_file():
    raise SystemExit(f'NativeAES ABI fixture missing: {ABI}')

record = json.loads(RECORD.read_text().strip().rstrip(','))
OUT.mkdir(parents=True, exist_ok=True)


def compile_command(source, destination):
    arguments = record['arguments']
    command = []
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value == record['file']:
            command.append(str(source))
        elif value == '-o':
            command.extend(['-o', str(destination)])
            index += 1
        elif value == '-Xclang' and arguments[index + 1].startswith('-W'):
            index += 1
        elif not value.startswith('-W'):
            command.append(value)
        index += 1
    command.extend(['-Wall', '-Wextra', '-Wno-error', '-Wno-unknown-warning-option',
                    '-Wno-missing-field-initializers', '-Wno-macro-redefined', '-Wno-unused-parameter',
                    '-Wno-c99-designator', '-Wno-reorder-init-list', '-Wno-deprecated-enum-enum-conversion',
                    '-Wno-unnecessary-virtual-specifier', '-std=gnu++17',
                    '-I', str(CRYPTO), '-I', str(ROOT / '.cache/xnu-work/osfmk')])
    return command


def build_software_aes_bindings(abi_path, obj_path, out_dir, triple):
    """Bind the source AES subclass to measured, unchanged original ARM64 methods.

    Copied from the dting 24B156 scripts/build-diting-ios27-drivers.py; the
    addresses belong to the 24B156 kernelcache pinned in board.toml.
    """
    abi = json.loads(abi_path.read_text())
    if int(abi['instance_size'], 16) != 0x120:
        raise RuntimeError(f'Unexpected IOAESAccelerator instance_size: {abi["instance_size"]}')
    raw = obj_path.read_bytes()
    magic, cpu, _, _, count = struct.unpack_from('<5I', raw)
    if magic != 0xfeedfacf or cpu != 0x100000c:
        raise RuntimeError('Expected arm64 Mach-O object for NativeAES27')
    commands, segments, offset = [], [], 32
    for _ in range(count):
        command, size = struct.unpack_from('<2I', raw, offset)
        commands.append((command, offset, size))
        if command == 0x19:
            nsects = struct.unpack_from('<I', raw, offset + 64)[0]
            sections = []
            for i in range(nsects):
                at = offset + 72 + 80 * i
                va, length, fileoff = struct.unpack_from('<QQI', raw, at + 32)
                sections.append({'va': va, 'size': length, 'fileoff': fileoff, 'command_offset': at})
            segments.append({'sections': sections})
        offset += size
    st = next(p for c, p, _ in commands if c == 2)
    sy, scount, strings, _ = struct.unpack_from('<4I', raw, st + 8)
    syms = []
    for i in range(scount):
        ix, kind, _, _, va = struct.unpack_from('<IBBHQ', raw, sy + i * 16)
        syms.append((raw[strings + ix:raw.index(b'\0', strings + ix)].decode(), va, kind))
    vtable = next(va for name, va, _ in syms if name == '__ZTV9NativeAES')
    entries = {}
    for segment in segments:
        for sec in segment['sections']:
            if sec['va'] <= vtable < sec['va'] + sec['size']:
                ro, rc = struct.unpack_from('<2I', raw, sec['command_offset'] + 56)
                for i in range(rc):
                    off, bits = struct.unpack_from('<2I', raw, ro + i * 8)
                    if bits >> 27 & 1 and bits >> 25 & 3 == 3 and bits >> 28 == 11:
                        word = struct.unpack_from('<Q', raw, sec['fileoff'] + off)[0]
                        entries[sec['va'] + off] = (syms[bits & 0xffffff][0], word)
    slots = [(int(t, 16), int(d, 16)) for t, d in abi['slots']]
    slide = int(abi['collection_slide'], 16)
    base = abi.get('base_slots', 168)
    compiled = [entries.get(vtable + 16 + i * 8) for i in range(len(slots))]
    if not all(compiled) or (vtable + 16 + len(slots) * 8) in entries:
        raise RuntimeError(f'NativeAES vtable size mismatch (expected {len(slots)})')
    bindings = {name: int(va, 16) + slide for name, va in abi['bindings'].items()}
    family = ('19IOCryptoAccelerator', '16IOAESAccelerator')
    own = ('__ZN9NativeAES', '__ZNK9NativeAES')
    for i, (name, word) in enumerate(compiled):
        if not (word >> 63 and (word >> 48) & 1 and ((word >> 49) & 3) == 0 and ((word >> 32) & 0xffff) == slots[i][1]):
            raise RuntimeError(f'AES slot {i} ({name}) diversity mismatch: got {((word >> 32) & 0xffff):#x}, want {slots[i][1]:#x}')
        if name.startswith(own):
            continue
        if any(c in name for c in family):
            expected = slots[i][0] + slide
            if bindings.setdefault(name, expected) != expected:
                raise RuntimeError(f'AES slot {i} ({name}) binding mismatch')
        elif i >= base:
            raise RuntimeError(f'AES slot {i} ({name}) unexpected non-family method above IOService base {base}')
    used = {n for n, _, k in syms if k == 1 and any(c in n for c in family)}
    missing = sorted(used - set(bindings))
    if missing:
        raise RuntimeError(f'Unbound SoftwareAES imports: {missing}')
    used |= {e[0] for e in compiled if not e[0].startswith(own) and any(c in e[0] for c in family)}
    text, addresses = '.text\n.p2align 2\n', ''
    for name in sorted(used):
        va = bindings[name]
        if name.endswith('10gMetaClassE') or name.startswith('__ZTV'):
            addresses += f'.globl {name}\n.set {name}, {va:#x}\n'
        else:
            addresses += f'.globl {name}.original\n.set {name}.original, {va:#x}\n'
            text += f'.globl {name}\n{name}:\n bti c\n b {name}.original\n'
    bind_s = out_dir / 'aes-original-bindings.S'
    addr_s = out_dir / 'aes-original-addresses.S'
    bind_s.write_text(text)
    addr_s.write_text(addresses)
    bind_o = out_dir / 'aes-original-bindings.o'
    addr_o = out_dir / 'aes-original-addresses.o'
    subprocess.run(['xcrun', 'clang', '-target', triple, '-c', str(bind_s), '-o', str(bind_o)], check=True)
    subprocess.run(['xcrun', 'clang', '-target', triple, '-c', str(addr_s), '-o', str(addr_o)], check=True)
    return [bind_o, addr_o]


CONSTRUCTOR = '__GLOBAL__sub_I_NativeAES27.cpp'


def find_xcode_objcopy():
    """Return Xcode's llvm-objcopy (LLVM 21 in Xcode 26) when present.

    The standalone LLVM 19.1.7 the CI downloads rejects the Mach-O
    --remove-section/--globalize-symbol options; LLVM 20 added them. Xcode
    26.6's toolchain carries LLVM 21, so prefer that tool and fall back to the
    direct Mach-O edit when xcrun cannot find it or the command fails.
    """
    try:
        found = subprocess.run(['xcrun', '--find', 'llvm-objcopy'],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except FileNotFoundError:
        return None
    path = found.stdout.strip()
    if found.returncode == 0 and path and Path(path).is_file():
        return path
    return None


def defer_mod_init(source, destination):
    """Drop the __DATA,__mod_init_func pointer and globalize the constructor.

    OSlibkernInit() runs the kernel's own __mod_init_func entries, so a
    force-loaded object's static constructor would register the NativeAES
    metaclass before IOCryptoAcceleratorFamily exists. The CI's LLVM 19
    llvm-objcopy rejects --remove-section and --globalize-symbol for Mach-O, so
    edit the object directly: zero the section and set N_EXT on the constructor
    symbol that NativeAESProbe27.cpp calls through its asm label.
    """
    raw = bytearray(source.read_bytes())
    magic, cpu, _, filetype, ncmds, _ = struct.unpack_from('<IiiIII', raw, 0)
    if magic != 0xfeedfacf or cpu != 0x100000c or filetype != 1:
        raise RuntimeError(f'{source.name}: not an arm64 Mach-O object')
    offset, removed, symtab = 32, False, None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', raw, offset)
        if cmd == 0x19:  # LC_SEGMENT_64
            nsects = struct.unpack_from('<I', raw, offset + 64)[0]
            for i in range(nsects):
                at = offset + 72 + 80 * i
                sectname = bytes(raw[at:at + 16]).split(b'\0')[0].decode()
                segname = bytes(raw[at + 16:at + 32]).split(b'\0')[0].decode()
                if segname == '__DATA' and sectname == '__mod_init_func':
                    if struct.unpack_from('<Q', raw, at + 40)[0]:
                        struct.pack_into('<Q', raw, at + 40, 0)  # size
                        struct.pack_into('<I', raw, at + 48, 0)  # offset
                        struct.pack_into('<I', raw, at + 56, 0)  # reloff
                        struct.pack_into('<I', raw, at + 60, 0)  # nreloc
                        removed = True
        elif cmd == 0x02:  # LC_SYMTAB
            symtab = offset
        offset += cmdsize
    if not removed:
        raise RuntimeError(f'{source.name}: no __DATA,__mod_init_func section')
    if symtab is None:
        raise RuntimeError(f'{source.name}: no symbol table')
    symoff, nsyms, stroff, _ = struct.unpack_from('<4I', raw, symtab + 8)
    found = []
    for i in range(nsyms):
        at = symoff + 16 * i
        strx, ntype = struct.unpack_from('<IB', raw, at)
        name = bytes(raw[stroff + strx:raw.index(b'\0', stroff + strx)]).decode()
        if name.startswith('__GLOBAL__sub_I_'):
            found.append(name)
            if name == CONSTRUCTOR:
                struct.pack_into('<B', raw, at + 4, ntype | 0x01)  # N_EXT
    if CONSTRUCTOR not in found:
        raise RuntimeError(f'{source.name}: constructor symbol missing; saw {found}')
    destination.write_bytes(raw)


objects = []
for source in SOURCES:
    destination = OUT / (source.stem + '.o')
    command = compile_command(source, destination)
    (OUT / (source.stem + '.command.json')).write_text(json.dumps(command, indent=2) + '\n')
    result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    (OUT / (source.stem + '.log')).write_text(result.stdout)
    if result.returncode:
        raise SystemExit(source.name + ': compile failed\n' + result.stdout[-4000:])
    check_object(destination.read_bytes(), source.name)
    if source.name == 'NativeAES27.cpp':
        for bound in build_software_aes_bindings(ABI, destination, OUT, TRIPLE):
            check_object(bound.read_bytes(), bound.name)
            objects.append(bound)
        # OSlibkernInit() runs the kernel's __mod_init_func entries, so the
        # pointer must go; the probe calls the constructor after preModLoad.
        late = destination.with_suffix('.late.o')
        objcopy = find_xcode_objcopy()
        if objcopy:
            result = subprocess.run([objcopy, '--remove-section=__DATA,__mod_init_func',
                                     f'--globalize-symbol={CONSTRUCTOR}',
                                     str(destination), str(late)],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            (OUT / 'objcopy.log').write_text(f'{objcopy}\n{result.stdout}')
            if result.returncode or not late.is_file():
                print('NativeAES: xcrun llvm-objcopy rejected the Mach-O options; editing directly')
                defer_mod_init(destination, late)
            else:
                print(f'NativeAES: mod_init dropped with {objcopy}')
        else:
            print('NativeAES: xcrun llvm-objcopy unavailable; editing the Mach-O object directly')
            defer_mod_init(destination, late)
        destination = late
    objects.append(destination)
    print(f'NativeAES: {source.name} compiled for {TRIPLE}')

archive = OUT / 'libNativeAES.a'
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', archive, *map(str, objects)], check=True)
print(f'NativeAES: build, {TRIPLE} object audit and ABI binding passed')
