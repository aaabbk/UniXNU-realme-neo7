# Verification record

**Repository state:** created 2026-12-23. Host checks only; no kernel/UEFI build, no boot image,
no device run. The previous route (`YukinoXNU` v234 LK) is unchanged and remains the rollback.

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

- `uefi-realme-neo7` does not exist: `board.toml [firmware]`, `[bootimg] dtb` and the boot image
  contract are pending (M2).
- `payload.adt.owned_memory_size` for this 16 GiB board and the excluded-range policy are pending (M3).
- `payload.adt.root_match_volume_uuid` and the final iPhone iOS 27 root/profile are pending (M4).
- `NativeMtkUfs`, display, input and GPU components are not selected yet (M4/M5).

## Keep outside Git

IPSW files, kernelcache, root/userdata images, trust caches, firmware binaries, generated FDs,
logs and build output are not committed. Their hashes and paths belong here or in the project
documents under `/root/XNU/文档/`.
