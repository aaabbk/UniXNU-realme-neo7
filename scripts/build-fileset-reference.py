#!/usr/bin/env python3
"""Build the prelink fileset reference on macOS (LTO) or Linux (snapshot).

The iOS 27 profile points --fileset-reference at the same output path. Linux
cctools/ld64 cannot consume LTO bitcode, so that host builds the symbol-bearing
snapshot instead; the macOS builder keeps the qualified LTO reference.
"""
import platform
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
command = [
    sys.executable,
    str(root / "scripts" / "build-fileset-release-reference.py"),
    *sys.argv[1:],
]
if platform.system() == "Darwin":
    command.append("--lto")
raise SystemExit(subprocess.call(command))
