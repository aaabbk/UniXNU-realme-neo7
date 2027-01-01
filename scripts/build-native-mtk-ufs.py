#!/usr/bin/env python3
"""Build the QEMU-only 24B156 NativeMtkUfs transport and read-only block nub.

The transport matches IOBSD normally. The source bridge and its subclass must
not register before the prelinked IOStorageFamily defines IOBlockStorageDevice.
"""
import json
import os
import runpy
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from kernel_target import TRIPLE, check_object  # noqa: E402

# The assembled tree copies the device repository scripts, but links only the
# cache: driver modules selected in UniXNU's components.toml (NativeMtkUfs is
# not in the catalog yet).  The kernel build exports UNIXNU_DEVICE, so read the
# driver from the device repository; a direct run from this repository uses
# ROOT, which is the device repository itself.
DEVICE = Path(os.environ.get('UNIXNU_DEVICE') or ROOT).resolve()
SOURCE = DEVICE / 'drivers/NativeMtkUfs/NativeMtkUfs.cpp'
RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
OUT = ROOT / 'build/native-mtk-ufs'
STORAGE = ROOT / 'refer/IOStorageFamily'
HEADERS = ROOT / 'build/storage-abi'
STORAGE_REVISION = '7edb88fbae296fb7c8ce2f64e115e116e566d51c'
CTOR = b'__GLOBAL__sub_I_IOBlockStorageDevice.cpp'


def storage_bridge():
    # The pinned UniXNU kernel step verifies the clean IOStorageFamily checkout
    # and copies its headers immediately before running the archive builders.
    report = json.loads((HEADERS / 'headers.json').read_text())
    if (TRIPLE != 'arm64e-apple-ios27.2' or os.environ.get('UNIXNU_IPSW_BUILD') != '24B156'
            or report['source_revision'] != STORAGE_REVISION
            or Path(report['source']) != STORAGE.resolve()):
        raise SystemExit('QEMU NativeMtkUfs requires the arm64e 24B156 IOStorageFamily pin')
    original = (STORAGE / 'IOBlockStorageDevice.cpp').read_text()
    macro = 'OSDefineMetaClassAndAbstractStructors(IOBlockStorageDevice,IOService)'
    if original.count(macro) != 1:
        raise SystemExit('Pinned IOBlockStorageDevice registration macro changed')
    # Keep the C++ type (including arm64e dispatch signatures), not a second
    # registration under the kext's name. One TU fixes the constructor order.
    source = OUT / 'IOBlockStorageDevice.cpp'
    source.write_text(original.replace(macro, '''
#include "NativeMtkUfsBlock.h"
#if TARGET_OS_OSX || !defined(__arm64e__)
#error Wrong IOBlockStorageDevice ABI for 24B156
#endif
extern const OSMetaClass *gMtkUfsStorageParent;
OSDefineMetaClassWithInit(IOBlockStorageDevice, IOService, )
IOBlockStorageDevice::MetaClass::MetaClass()
    : OSMetaClass("MtkUfsBlockStorageBridge", gMtkUfsStorageParent, sizeof(IOBlockStorageDevice)) {}
OSDefineAbstractStructors(IOBlockStorageDevice, IOService)
OSDefineOperatorMethods(IOBlockStorageDevice)
OSDefineMetaClassAndStructors(NativeMtkUfsBlock, IOBlockStorageDevice)
'''))
    return source


def defer_storage(obj):
    """Apply the NativeAES late-init convention without LLVM 19's unsupported Mach-O flags."""
    data = bytearray(obj.read_bytes())
    check_object(data, obj.name)
    offset = 32
    initializers = []
    constructors = []
    for _ in range(struct.unpack_from('<I', data, 16)[0]):
        command, size = struct.unpack_from('<II', data, offset)
        if command == 0x19:  # LC_SEGMENT_64
            for i in range(struct.unpack_from('<I', data, offset + 64)[0]):
                at = offset + 72 + 80 * i
                section, segment = struct.unpack_from('<16s16s', data, at)
                if section.rstrip(b'\0') in (b'__mod_init_func', b'__init_offsets'):
                    initializers.append((segment.rstrip(b'\0'), section.rstrip(b'\0'),
                                         struct.unpack_from('<Q', data, at + 40)[0], at))
        elif command == 0x02:  # LC_SYMTAB
            symbols, count, strings = struct.unpack_from('<III', data, offset + 8)
            for i in range(count):
                at = symbols + i * 16
                index, kind = struct.unpack_from('<IB', data, at)
                if kind & 0x0e == 0x0e and data.startswith(CTOR + b'\0', strings + index):
                    constructors.append(at)
        offset += size
    if (len(initializers) != 1 or initializers[0][:3] != (b'__DATA', b'__mod_init_func', 8)
            or len(constructors) != 1):
        raise SystemExit(f'{obj}: expected one storage initializer and {CTOR!r}, got {initializers}, {constructors}')
    # Leave the compiler's vtables and authenticated relocations untouched.
    section = initializers[0][3]
    struct.pack_into('<QI', data, section + 40, 0, 0)  # size, file offset
    struct.pack_into('<II', data, section + 56, 0, 0)  # relocation offset, count
    data[constructors[0] + 4] |= 0x01  # N_EXT: called by NativeMtkUfs after preModLoad
    late = obj.with_suffix('.late.o')
    check_object(data, late.name)
    late.write_bytes(data)
    return late


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    record = json.loads(RECORD.read_text().strip().rstrip(','))
    compile_command = runpy.run_path(str(ROOT / 'scripts/build-sheng-source-drivers.py'))['compile_command']
    includes = ['-I', str(HEADERS / 'include'), '-I', str(SOURCE.parent),
                '-I', str(ROOT / '.cache/xnu-work/osfmk')]
    flags = ['-Wno-unknown-warning-option', '-Wno-missing-field-initializers', '-Wno-macro-redefined']
    objects = []
    for source in (SOURCE, storage_bridge()):
        obj = OUT / (source.stem + '.o')
        command = compile_command(record, source, obj, includes, flags)
        if source != SOURCE:
            command.append('-Wno-error')  # pinned source calls its deprecated doSynchronizeCache
        (OUT / (source.stem + '.command.json')).write_text(json.dumps(command, indent=2) + '\n')
        result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        (OUT / (source.stem + '.log')).write_text(result.stdout)
        if result.returncode:
            raise SystemExit(source.name + ': compile failed\n' + result.stdout[-4000:])
        check_object(obj.read_bytes(), source.name)
        objects.append(obj if source == SOURCE else defer_storage(obj))
    archive = OUT / 'libNativeMtkUfs.a'
    archive.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', archive, *objects], check=True)
    print(f'NativeMtkUfs: QEMU {TRIPLE} transport and deferred storage classes built')


if __name__ == '__main__':
    main()
