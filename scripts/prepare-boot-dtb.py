#!/usr/bin/env python3
"""Copy the board boot firmware DTB that unixnu bootimg appends to boot.img.

The source is the stock vendor_boot DTB kept under the device repository
(dts/boot-vendor.dtb) so the boot image uses the exact bytes the vendor
bootloader was built with, not a dtc round-trip. Run as a [firmware]
preflight with cwd at the assembled build tree and UNIXNU_DEVICE set.
"""
import hashlib
import os
import shutil
import sys
from pathlib import Path

SOURCE_SHA256 = '9fe08517b8ef26752c70b1214499f182e55faf9809e564c715506873dd9511c3'
SOURCE = Path('dts/boot-vendor.dtb')
OUTPUT = Path('build/realme-neo7/boot.dtb')


def main():
    device = os.environ.get('UNIXNU_DEVICE')
    if not device:
        sys.exit('prepare-boot-dtb: UNIXNU_DEVICE is not set')
    source = Path(device) / SOURCE
    if not source.is_file():
        sys.exit(f'prepare-boot-dtb: missing {source}')
    data = source.read_bytes()
    if data[:4] != b'\xd0\x0d\xfe\xed':
        sys.exit(f'prepare-boot-dtb: {source} is not a flattened device tree')
    digest = hashlib.sha256(data).hexdigest()
    if digest != SOURCE_SHA256:
        sys.exit(f'prepare-boot-dtb: {source} sha256 {digest} does not match the stock vendor DTB')
    output = Path.cwd() / OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_name(output.name + '.tmp')
    shutil.copyfile(source, pending)
    pending.replace(output)
    print(f'boot dtb: {output} ({len(data)} bytes, sha256 {digest})')


if __name__ == '__main__':
    main()
