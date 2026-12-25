#!/usr/bin/env python3
"""Verify the P1 pmsg ownership contract in the board UEFI sources.

This is a source contract, not a boot test. It pins the two ASCII boundaries,
the 64 KiB UEFI quota, the shared DBGC append semantics, the Logs reader's
segmentation, and the absence of the old console-ramoops entry point.
"""
import argparse
from pathlib import Path

UEFI_MODULES = (
    "PstorePmsgLib",
    "RealmeNeo7AndroidBoot",
    "RealmeNeo7Logs",
)


def require(text, needle, label):
    if needle not in text:
        raise SystemExit(f"{label}: missing required text: {needle!r}")


def reject(text, needle, label):
    if needle in text:
        raise SystemExit(f"{label}: found forbidden text: {needle!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--uefi",
        type=Path,
        default=Path(__file__).resolve().parent.parent / ".." / "uefi-realme-neo7",
        help="path to the board UEFI checkout",
    )
    args = parser.parse_args()
    uefi = args.uefi.resolve()

    header = (
        uefi
        / "Silicon/Silicium/SiliciumPkg/Include/Library/PstorePmsgLib.h"
    ).read_text()
    library = (
        uefi
        / "Silicon/Silicium/SiliciumPkg/Library/PstorePmsgLib/PstorePmsgLib.c"
    ).read_text()
    framebuffer = (
        uefi
        / "Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib/FrameBufferSerialPortLib.c"
    ).read_text()
    sec = (
        uefi / "Silicon/Silicium/SiliciumPkg/Sec/Sec.c"
    ).read_text()
    android = (
        uefi
        / "Platforms/Realme/RealmeNeo7Pkg/Application/RealmeNeo7AndroidBoot/RealmeNeo7AndroidBoot.c"
    ).read_text()
    logs = (
        uefi
        / "Platforms/Realme/RealmeNeo7Pkg/Application/RealmeNeo7Logs/RealmeNeo7Logs.c"
    ).read_text()
    dsc_inc = (
        uefi / "Silicon/Silicium/SiliciumPkg/SiliciumPkg.dsc.inc"
    ).read_text()
    board_dsc = (
        uefi / "Platforms/Realme/RealmeNeo7Pkg/RealmeNeo7.dsc"
    ).read_text()
    board_dxe = (
        uefi / "Platforms/Realme/RealmeNeo7Pkg/Include/DXE.inc"
    ).read_text()

    # Physical ring and its ownership budget.
    for needle in (
        "PSTORE_PMSG_PHYS_BASE",
        "0x480F0000",
        "PSTORE_PMSG_SIZE",
        "0x00080000",
        "PSTORE_PMSG_QUOTA",
        "0x00010000",
        '"==UNXNU-PMSG-UEFI-BEGIN=="',
        '"==UNXNU-PMSG-ANDROID-BEGIN=="',
        "PSTORE_PMSG_UEFI_DATA_LIMIT",
    ):
        require(header, needle, "PstorePmsgLib.h")

    # Writer: append-only DBGC, quota enforced by PstorePmsgWrite, shared view.
    for needle in (
        "PstorePmsgBegin",
        "PstorePmsgAndroidBegin",
        "PstorePmsgWrite",
        "PstorePmsgView",
        "PSTORE_PMSG_UEFI_DATA_LIMIT",
        "PmsgIsValid",
        "if (Used >= Limit)",
    ):
        require(library, needle, "PstorePmsgLib.c")
    reject(library, "ZeroMem (Ring", "PstorePmsgLib.c must not clear a DBGC ring")

    # SEC starts the UEFI segment before anything can stall.
    require(sec, "#include <Library/PstorePmsgLib.h>", "Sec.c")
    sec_entry = sec[sec.index("SecEntry (VOID)"):]
    require(sec_entry, "PstorePmsgBegin ();", "SecEntry")
    if sec_entry.index("PstorePmsgBegin ();") >= sec_entry.index("SecMain ();"):
        raise SystemExit("SecEntry: the UEFI pmsg marker must be written before SecMain")
    reject(sec, "PstoreLogBegin", "Sec.c")

    # The UEFI console route goes through the quota-aware helper.
    require(
        framebuffer,
        "#include <Library/PstorePmsgLib.h>",
        "FrameBufferSerialPortLib.c",
    )
    require(
        framebuffer,
        "PstorePmsgWrite (Buffer, NumberOfBytes);",
        "FrameBufferSerialPortLib.c",
    )
    reject(framebuffer, "K70U_UEFI_PSTORE_BEGIN", "FrameBufferSerialPortLib.c")
    reject(framebuffer, "PSTORE_BUFFER", "FrameBufferSerialPortLib.c")

    # The Android kernel is copied while UEFI is still live. After
    # ExitBootServices only the Android marker and its fence precede the SMC.
    require(android, "#include <Library/PstorePmsgLib.h>", "RealmeNeo7AndroidBoot.c")
    entry = android[android.index("RealmeNeo7AndroidBootEntry ("):]
    copy_at = entry.index("CopyMem (")
    exit_at = entry.index("Status = ExitBootServicesForKernel (ImageHandle);")
    marker_at = entry.index("PstorePmsgAndroidBegin ();")
    fence_at = entry.index("MemoryFence ();", marker_at)
    handoff_at = entry.index("AndroidHandoff (FdtAddress, ANDROID_LOAD_ADDRESS);")
    if not (copy_at < exit_at < marker_at < fence_at < handoff_at):
        raise SystemExit(
            "AndroidBoot: copy must precede ExitBootServices; marker/fence must "
            "follow it and precede AndroidHandoff"
        )
    after_marker = entry[marker_at:handoff_at]
    if "WriteBackInvalidateDataCacheRange" in after_marker:
        raise SystemExit(
            "AndroidBoot: do not run by-VA cache maintenance on uncached pmsg "
            "after ExitBootServices"
        )

    # Logs reads pmsg only and splits it at the explicit boundaries.
    require(logs, "#include <Library/PstorePmsgLib.h>", "RealmeNeo7Logs.c")
    for needle in (
        "PstorePmsgView",
        "unowned tail (no Android boundary)",
        "transitional pmsg; not final",
        "UEFI log",
    ):
        require(logs, needle, "RealmeNeo7Logs.c")
    for needle in (
        "PSTORE_CONSOLE",
        "FindAndroidConsole",
        "IsPlausibleConsoleZone",
        "console-ramoops",
        "Android kernel console (ramoops",
    ):
        reject(logs, needle, "RealmeNeo7Logs.c")

    # Shared library resolution for all three consumers.
    require(
        dsc_inc,
        "PstorePmsgLib|SiliciumPkg/Library/PstorePmsgLib/PstorePmsgLib.inf",
        "SiliciumPkg.dsc.inc",
    )
    for rel in (
        "Silicon/Silicium/SiliciumPkg/Sec/Sec.inf",
        "Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib/FrameBufferSerialPortLib.inf",
        "Platforms/Realme/RealmeNeo7Pkg/Application/RealmeNeo7AndroidBoot/RealmeNeo7AndroidBoot.inf",
        "Platforms/Realme/RealmeNeo7Pkg/Application/RealmeNeo7Logs/RealmeNeo7Logs.inf",
    ):
        require((uefi / rel).read_text(), "PstorePmsgLib", rel)

    # P1 still keeps UFS out of the firmware.
    for source_name, source in (("RealmeNeo7.dsc", board_dsc), ("DXE.inc", board_dxe)):
        for driver in ("MtkUfsDxe", "UfsPassThruDxe", "ScsiBusDxe", "ScsiDiskDxe"):
            reject(source, driver, source_name)

    print(f"pmsg ownership contract: OK ({uefi})")


if __name__ == "__main__":
    main()
