# Verification record

**Repository state:** created 2026-12-23. Host checks only; no kernel/UEFI build, no boot image,
no device run. The previous route (`YukinoXNU` v234 LK) is unchanged and remains the rollback.
Boot-path sources were updated on 2026-12-23 (stock vendor DTB preflight, runtime `tool`,
`gpu_addon = false`, image limits, CLANGPDB); these host checks are recorded below.

## Host checks (2026-12-23, aarch64 Linux)

| Step | Command | Result |
| --- | --- | --- |
| resolve defconfig | `cd /root/XNU/UniXNU && ./unixnu defconfig realme-neo7_defconfig -D ../UniXNU-realme-neo7` | exit 0; config written to `out/realme-neo7/ipados-27.0.1-24A446/realme-neo7/.config`; fetched the MT6989 common source at the pin |
| fetch / lock | `./unixnu fetch -D ../UniXNU-realme-neo7` | exit 0; wrote `unixnu.lock` with `mt6989 = 1e38ac7b45376680024d5da1217a9d6d7d463215`, `xnu = ac9718fb1af618d5ce8678d0dc6e8a58f252216f`, edk2 `cfb93724a06f`, libplatform `b7ed7cf5cf7d` |
| status | `./unixnu status --json -D ../UniXNU-realme-neo7` | exit 0; `board.arch.page_size = 16384` (board override; the arm64e profile itself says 4096); profile = `ipados-27.0.1-24A446`; 8 components; 98 XNU patches in the inherited chain |
| tree | `./unixnu tree -D ../UniXNU-realme-neo7` | exit 0; build tree assembled under `out/realme-neo7/ipados-27.0.1-24A446/realme-neo7/tree` |
| record check | `python3 scripts/porting-record.py check --device ../UniXNU-realme-neo7` | exit 0; `realme-neo7: 14 structured areas checked` |
| DTS compile | `dtc -I dts -O dtb -o /tmp/realme-neo7.dtb -i out/feeds/UniXNU-mt6989-common-838489ef/dts dts/realme-neo7.dts` | exit 0 |
| packaging dry run | `scripts/package.sh --dry-run --os 27 --page-size 16k --gpu-backend native` | exit 0; resolves the release command without building |
| boot DTB preflight | `cd out/realme-neo7/ipados-27.0.1-24A446/realme-neo7/tree && env UNIXNU_DEVICE=/root/XNU/UniXNU-realme-neo7 python3 scripts/prepare-boot-dtb.py` | exit 0; `build/realme-neo7/boot.dtb` = 462,416 B, sha256 `9fe08517b8ef26752c70b1214499f182e55faf9809e564c715506873dd9511c3` (exact `dts/boot-vendor.dtb` copy) |
| BOOTSHIM assemble check | `aarch64-linux-gnu-gcc -c -DFD_BASE=0x40400000 -DFD_SIZE=0x200000 -DREQUIRES_KERNEL_HEADER=1 BootShim/BootShim.S` (in `uefi-realme-neo7`) | exit 0; `_Payload` at 0x160 in this cross-assembler check; **not** an EDK2/clang UEFI build |
| memory map regeneration | `python3 work/unixnu-migration/build-memory-map.py` | 103 entries (48 live reserved, 3 reserved handoff (LK DTB, Display, Mailbox), 4 boot/heap, 34 free, 14 MMIO); no overlaps; `Payload Mailbox` 0xA70FF000+0x1000 present |

## What these checks do and do not prove

- They prove the format 2 configuration, source pins, DTS syntax, record schema and the host-side
  assembly path resolve.
- They do **not** prove a kernel build, prelink result, UEFI firmware, payload, boot image or any
  device behaviour.
- The 16 KiB gate is resolved **only at configuration level**: `board.toml [arch] page_size = 16384`
  overrides the arm64e profile's 4096, and `configs/realme-neo7_defconfig` sets
  `CONFIG_XNU_ARM64_16K_PAGES=y`. The built kernel's page shift is still unverified (plan D2).
- The package script's default defconfig is selected from `[package.defconfig]`; there is only the
  16 KiB defconfig today and no 4 KiB fallback. A 4 KiB build is not authorized without the owner.

## Blocking inputs

- `uefi-realme-neo7` exists as source only; no EDK2/clang build has run. `BootShim Source` and
  `UEFI FD` (0x40400000 placeholder) must be updated after the first actual payload size is known;
  the embedded-payload mailbox and boot DTB have not been exercised on hardware.
- `payload.adt.owned_memory_size` for this 16 GiB board and the excluded-range policy are pending (M3).
- `payload.adt.root_match_volume_uuid` and the final iPhone iOS 27 root/profile are pending (M4).
- `NativeMtkUfs`, display, input and GPU components are not selected yet (M4/M5).

## Keep outside Git

IPSW files, kernelcache, root/userdata images, trust caches, firmware binaries, generated FDs,
logs and build output are not committed. Their hashes and paths belong here or in the project
documents under `/root/XNU/文档/`.
