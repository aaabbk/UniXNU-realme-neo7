# UniXNU-realme-neo7

Device repository for the realme Neo7 (RMX5060 / RE6022L1, MediaTek MT6989 / Dimensity 9300, 16 GiB).
It follows UniXNU's [Port a device](https://unixnu.com/porting/) and
[device repository](https://unixnu.com/porting/device-repository) format 2.

**State (2026-12-24):** Ubuntu 24.04 CI run `51499471332` (`package-linux`, device `f526058`,
UEFI `4830e304cd`) rebuilt the full UniXNU package after moving `FD_BASE` past the embedded
payload: a 16 KiB XNU kernel, a 192 MiB payload, a 2 MiB UEFI FD and an Android boot v4
`boot.img` (30,863,360 B, sha256 `b93a5799...`). The BootShim header has
`text_offset=0x42000000` and `image_size=0x1EE4150`; the embedded FD (sha256 `1a02716e...`)
contains the BootShim Source reservation `0x40000000+0x1EE5000`, UEFI FD `0x42000000+0x200000`,
UEFI Stack `0x42200000+0x40000` and DXE Heap `0x42280000+0x1000000`. The artifacts and hashes
were downloaded and checked on the host. The prelink is not mapping-complete (479 unresolved
sites, 2337 stubbed sites), `hardware_tested=false`, and no device run has happened; the first
`fastboot boot` is the owner's decision. Run `51465075264` is history only (old
`FD_BASE=0x40400000` image, not for device use). The verified boot outputs are retained at
`/mnt/DSH-GO/XNU/XNU-boot-unixnu-51499471332.img` and the same-name `.json`; temporary CI
downloads are removed after verification.

The previous route, `YukinoXNU` (LK) → XNU, stays untouched as the v234 rollback and hardware
reference. Its 279-site prelink fixture and `collection.img` are not imported.

## Repository map

- `board.toml` — board identity, MT6989 source, first bring-up component list, DTS entry, xnu
  partition geometry, payload/ADT inputs, packaging contract.
- `feeds.toml` — shared MT6989 source pin (`woaphone/UniXNU-mt6989-common`).
- `configs/realme-neo7_defconfig` — 16 KiB CPU kernel configuration, paired with `patches/xnu/series`.
- `dts/realme-neo7.dts` — board hardware record: 16 GiB DRAM, reserved regions, UFS, panel and keys.
  It includes `mt6989.dtsi` and is the format 2 ADT input.
- `dts/boot-vendor.dtb` — stock vendor_boot DTB, copied by the firmware preflight to
  `build/realme-neo7/boot.dtb` for the boot image.
- `porting.toml` — machine-readable record of every area; packaging, firmware and memory are
  `host-verified`, configuration is `implemented`, and device behaviour remains unverified.
- `scripts/package.sh` — official device packaging wrapper (do not edit; board values live in `board.toml`).
- `scripts/policies/realme-neo7/prelink-regression.json` — board-local prelink baseline (311 missing
  targets over 479 sites; 1913 stubbed targets over 2337 sites).
- `scripts/prepare-boot-dtb.py` — `[firmware] preflight` script that stages the boot DTB.
- `scripts/verify-boot-artifact.py` — host verifier for a downloaded `linux-images-27` artifact
  (boot header, gzip/DTB, BootShim `text_offset`/`image_size`, embedded payload, FAT tree and
  receipt hashes; `--fd-base` defaults to `0x42000000`).
- `.github/workflows/` — `porting-record.yml`, `package-linux.yml` (Ubuntu full package),
  `package.yml` (macOS) and `uefi-fd.yml`.
- `proprietary-files.txt`, `local.toml.example`, `.gitignore` — proprietary inputs and local overrides
  stay out of Git.

## Hardware inputs (source-backed)

| Item | Value | Source |
| --- | --- | --- |
| SoC / DRAM | MT6989, 0x40000000, 16 GiB | `/root/XNU/dts/live.dts` `memory@40000000` |
| CPUs | 8 × MT6989, affinities 0x0–0x700, 13 MHz timer, GICv3 | `dts/live.dts` `/cpus`; `UniXNU-mt6989-common` `dts/mt6989.dtsi` |
| UFS | host `0x112b0000` + `0x2a00`, syscon `0x112b8000` / `0x112bb000` | `dts/live.dts`; 文档/YukinoXNU/02 |
| Panel | 1264×2780 @120 Hz, DSI0 `0x1420a000`, framebuffer `0xfd72f000` + `0x28d0000` | 文档/YukinoXNU/02; `dts/live.dts` |
| Keys | MT6363 power/volume-up, volume-down on GPIO 11, KPD `0x1c00e000` | `YukinoXNU/devices/realme/RE6022L1/input/input.c`; 文档/YukinoXNU/02 |
| xnu partition | first `102,871,040`, last `124,891,127`, 4 KiB LBAs | 文档/YukinoXNU/02 §分区; 文档/YukinoXNU/11 §4.2/§5.2.2 |

## Resolve and inspect

From the `UniXNU` checkout:

```sh
./unixnu defconfig realme-neo7_defconfig -D ../UniXNU-realme-neo7
./unixnu fetch -D ../UniXNU-realme-neo7
./unixnu status --json -D ../UniXNU-realme-neo7
./unixnu tree -D ../UniXNU-realme-neo7
python3 scripts/porting-record.py check --device ../UniXNU-realme-neo7
```

The OS profile supplies the XNU version (`xnu-12377.121.6`, arm64e), the IPSW identity, the prelink
roots and the ADT identity. The final iPhone iOS 27 profile/root is a later decision.

## Gates and current limits

1. **16 KiB** — the arm64e profile still says `page_size = 4096`; the board override and
   `CONFIG_XNU_ARM64_16K_PAGES=y` produced a kernel whose `kernel.json` reports `page_size = 16384`
   (host-verified, plan D2).
2. **UEFI build** — `../uefi-realme-neo7` @ `4830e304cd` rebuilt the 2 MiB FD in run
   `51499471332` (sha256 `1a02716e...`), but it has not been run. The image has a
   `0x1EE4150`-byte shim+FD+payload at `0x40000000..0x41EE4150`, with BootShim
   `text_offset=0x42000000`, BootShim Source Reserved `0x40000000+0x1EE5000`, UEFI FD
   `0x42000000+0x200000`, UEFI Stack `0x42200000+0x40000` and DXE Heap
   `0x42280000+0x1000000`. Host-verified; not device-validated.
3. **Payload storage/root** — `owned_memory_size` for 16 GiB, the root-match UUID and the final
   iOS 27 root are pending (M3/M4). Do not copy rothko's 8 GiB values.
4. **Device run** — none. The image is host-verified packaging only; the prelink has 479
   unresolved sites and 2337 stubbed sites, and the boot image is not claimed to be bootable.

## Porting record

`porting.toml` is the shared maintainer/agent record. It follows the official schema and currently
has 14 areas: `packaging`, `firmware` and `memory` are `host-verified`, `configuration` is
`implemented`, and the remaining areas are `planned`. See the
[record guide](https://unixnu.com/porting/records).

## References

- [Port a device](https://unixnu.com/porting/)
- [Device repository](https://unixnu.com/porting/device-repository)
- [Device tree](https://unixnu.com/porting/device-tree)
- [Porting record](https://unixnu.com/porting/records)
- [Bring-up](https://unixnu.com/porting/bring-up)
- [UEFI firmware](https://unixnu.com/porting/uefi-firmware)
- [UFS](https://unixnu.com/porting/ufs)
- Project plan: `/root/XNU/文档/UniXNU计划/01-适配计划.md`
