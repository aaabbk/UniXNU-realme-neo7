# AGENTS.md — UniXNU-realme-neo7

Device repository for the realme Neo7 (RMX5060 / RE6022L1, MT6989, 16 GiB) UniXNU UEFI port.
This repository owns the board DTS, component selections, firmware contract, partition geometry,
payload inputs and packaging.

## Read first

Read `README.md`, `porting.toml` and the official guides before changing anything:

- [Port a device](https://unixnu.com/porting/)
- [Device repository](https://unixnu.com/porting/device-repository)
- [Device tree](https://unixnu.com/porting/device-tree)
- [Porting records](https://unixnu.com/porting/records)
- [Prelink](https://unixnu.com/concepts/prelink), [payload](https://unixnu.com/concepts/payload), [UEFI](https://unixnu.com/porting/uefi-firmware)
- [Bring-up](https://unixnu.com/porting/bring-up), [log capture](https://unixnu.com/porting/log-capture)

## Rules for this port

- The machine-readable source of truth is `board.toml` plus `porting.toml`. Keep the record aligned
  with actual source, host and device evidence. Use `implemented` for source work, `host-verified`
  for reproducible host results, and `device-verified` only when a captured device result identifies
  the image and revision.
- **Never write a partition and never `fastboot flash`.** Development boots use `fastboot boot` only.
  `boot-stock.img` is never modified. The v234 LK image and its evidence stay as the rollback.
- `boot_a` stays the v234 LK route until the owner decides otherwise (plan M6).
- **Do not copy rothko's hardware values.** It is the same SoC, not this board: its panel geometry,
  8 GiB owned-memory size, display layer addresses and firmware paths are not realme Neo7 facts.
- **Do not import the old LK XNU route**: no `YukinoPlatformExpert`, no 279-site prelink fixture,
  no `collection.img`. Use the format 2 XnuPrelink/OS profile path.
- LK C code is not compiled into UEFI or XNU. Only register order, constants, verified boundaries and
  test methods may be borrowed.
- Keep UEFI changes in the separate `uefi-realme-neo7` repository once it exists.
- Device names in resource records must match `[a-z0-9-]+`; this board's ID is `realme-neo7`.
- No IPSW, firmware, kernelcache, root image, pstore log or generated image is committed here.
- XNU/UEFI builds run on macOS with the Apple toolchain or on the Ubuntu 24.04 `package-linux`
  workflow; this aarch64 Linux host only does static resolution, DTS parsing, hashes and record
  checks. A host build is not a device run.
- Retain CI boot outputs at `/mnt/DSH-GO/XNU/` with the run id in the filename and a matching
  `.json` receipt; treat `/root/XNU/work/ci` as temporary and delete its downloads after
  verification.

## What is pending (do not fake)

| Item | State |
| --- | --- |
| `uefi-realme-neo7` firmware | host-built by CI run 51499471332 from `4830e304cd` (FD sha256 `1a02716e...`, BootShim `text_offset=0x42000000`); not run (M2) |
| 16 KiB CPU page size | host-verified in the built kernel (`kernel.json` `page_size=16384`); device run pending (D2 gate) |
| `owned_memory_size` for 16 GiB | not set (M3) |
| `root_match_volume_uuid` / iPhone iOS 27 root | not set (M4, owner decision) |
| `NativeMtkUfs` / display / input / GPU components | not selected yet (M4/M5) |
| Device run | none; boot.img is host-built only, `hardware_tested=false`, and no hardware claim exists |
