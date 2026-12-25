#!/usr/bin/env python3
"""Archive the optional platform hooks of package/LinkStubs.c for the kernel link."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from kernel_target import TRIPLE

# The device package/ directory appears as kits/<board.kit> in the assembled tree.
candidates = sorted(ROOT.glob('kits/*/LinkStubs.c'))
if len(candidates) != 1:
    raise SystemExit(f'expected exactly one kits/*/LinkStubs.c, found {len(candidates)}: {candidates}')
source = candidates[0]
out = ROOT / 'build/link-stubs'
out.mkdir(parents=True, exist_ok=True)
obj, archive = out / 'LinkStubs.o', out / 'libLinkStubs.a'
sdk = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
subprocess.run(['xcrun', '--sdk', 'iphoneos', 'clang', '-target', TRIPLE, '-isysroot', sdk,
                '-mkernel', '-Os', '-Wall', '-Werror',
                '-c', str(source), '-o', str(obj)], check=True)
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', str(archive), str(obj)], check=True)
print(archive)
