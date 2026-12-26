#!/usr/bin/env python3
"""Compile the realme NativeMtkUfs read-only UFS driver against the kernel ABI.

Reads the compile record that the XNU build left for iokit/IOPlatformExpert.cpp,
swaps in drivers/NativeMtkUfs/NativeMtkUfs.cpp, adds -Wall -Wextra -Werror and
the pinned IOStorageFamily headers, checks the Mach-O object target and writes
build/native-mtk-ufs/libNativeMtkUfs.a (force-loaded by realme-neo7_defconfig).
"""
import json
import os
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
if not SOURCE.is_file():
    raise SystemExit(f'NativeMtkUfs source missing: {SOURCE}')
RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
OUT = ROOT / 'build/native-mtk-ufs'

record = json.loads(RECORD.read_text().strip().rstrip(','))
OUT.mkdir(parents=True, exist_ok=True)
destination = OUT / 'NativeMtkUfs.o'
arguments = record['arguments']
command = []
index = 0
while index < len(arguments):
    value = arguments[index]
    if value == record['file']:
        command.append(str(SOURCE))
    elif value == '-o':
        command.extend(['-o', str(destination)])
        index += 1
    elif value == '-Xclang' and arguments[index + 1].startswith('-W'):
        index += 1
    elif not value.startswith('-W'):
        command.append(value)
    index += 1
command.extend(['-Wall', '-Wextra', '-Werror', '-Wno-unknown-warning-option',
                '-Wno-missing-field-initializers', '-Wno-macro-redefined', '-Wno-unused-parameter',
                '-Wno-c99-designator', '-Wno-reorder-init-list', '-Wno-deprecated-enum-enum-conversion',
                '-Wno-unnecessary-virtual-specifier', '-I', str(ROOT / '.cache/xnu-work/osfmk'),
                '-I', str(ROOT / 'build/storage-abi/include')])
(OUT / 'compile-command.json').write_text(json.dumps(command, indent=2) + '\n')
result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
(OUT / 'compile.log').write_text(result.stdout)
if result.returncode:
    raise SystemExit(result.stdout[-3500:])
check_object(destination.read_bytes(), 'NativeMtkUfs')
archive = OUT / 'libNativeMtkUfs.a'
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', archive, destination], check=True)
print(f'NativeMtkUfs: -Werror build and {TRIPLE} object audit passed')
