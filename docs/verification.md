# Verification record

**State (2026-12-23):** Ubuntu 24.04 CI run `51465075264` completed the first full UniXNU
package for realme Neo7: XNU kernel, payload and Android boot v4 `boot.img`. The artifacts were
downloaded and checked on the host. No device run has happened and no hardware boot is claimed.

**Build revisions:** device `f1a590d994e9dd7baaafa6255000ee2ab3f15938`,
UEFI `8bf1738d570883b27d0c15b2cda03c18c7907865`, UniXNU
`484b8a6c688ff05271750ee98a81ebfb4a422453`, XNU feed
`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.

## Full CI package (2026-12-23, Ubuntu 24.04)

Run `51465075264` (`package-linux`, `main`) resolved 6 components and 101 XNU patch entries and
completed these stages: kernel, prelink, UniXNU package, payload, firmware, boot image and
manifest verify. The `linux-images-27` artifact was downloaded to
`work/ci/run-51465075264-artifacts` and every output hash was recomputed.
`python3 scripts/verify-boot-artifact.py <artifact-dir>` performs the independent boot header,
embedded payload FAT tree and receipt check.

| Output | Size | SHA-256 | Checks |
| --- | ---: | --- | --- |
| `kernel.macho` | 95,158,272 B | `c69a1b942e0c8189f3ef096e18053fcc17149a37607078f680398c2f8c66ed06` | MH_FILESET; `page_size=16384`; `collection_slide=0x1f000000000`; prelink record `mapping_complete=false`, `loadable=false`, `runtime_qualified=false` |
| `payload.img` | 201,326,592 B | `2cff31ceaf9babdc5a433c94a04287f3d073c38b606ce3b1224316d4b7d6000b` | 192 MiB FAT32, label `UNIXNU`; contains `kernel.macho` with the same hash as above |
| `boot.img` | 30,863,360 B | `ca148c9125797c1f6d5dc02da463969f1eb66c71dccfcec3abbfcdb85711571b` | Android boot v4; header 1584 B; kernel field 30,851,240 B; ramdisk slot 0 B; embedded payload; `hardware_tested=false` |

### boot.img

- `boot.img` is 30,863,360 B = **45.99%** of the 64 MiB `boot_a` limit (67,108,864 B).
- Header: `ANDROID!`, `header_version=4`, `header_size=1584`, `signature_size=4096`,
  `kernel_size=30,851,240`, `ramdisk_size=0`, page size 4096.
- The kernel field is a gzip stream of 30,388,824 B followed by a 462,416 B appended DTB.
  The DTB SHA-256 `9fe08517b8ef26752c70b1214499f182e55faf9809e564c715506873dd9511c3`
  matches `boot.json` and the preflight `boot-vendor.dtb` copy.
- Decompressing the kernel field gives 32,391,504 B:
  **336 B BootShim + 2,097,152 B UEFI FD + 30,294,016 B encoded (uefi-chunks) payload**.
  `UNXNFAT1` starts at offset 2,097,488. The encoded payload decodes to the 192 MiB
  `payload.img`; the board limit `ramdisk_max_bytes` is 67,108,864 B.
- `boot.json` reports `kernel_sha256=ff1916d0...` (SHA-256 of the 30,851,240 B kernel field),
  `fd_sha256=selected_fd_sha256=56c4f5950c5a9b677c586c29ac812d6d1f384ce4c766fd1e0cfc56b1b56b504a`,
  `image_sha256` equal to the file hash above, and `image_bytes=30,863,360`.
- The boot image header command line is empty; the kernel arguments live in the payload's
  `/EFI/UniXNU/unixnu.toml` as `args = "-v serial=3"`.

### payload.img

- 201,326,592 B FAT32 (volume label `UNIXNU`), 192 MiB, 393,216 sectors.
- `/EFI/UniXNU/Payloads/kernel.macho` — 95,158,272 B, SHA-256 equal to the standalone artifact.
- `/EFI/UniXNU/Payloads/kernel.macho.adt` — 13,544 B, SHA-256
  `052938968655e49c5cc8ed0d0e0cc011c688a41f9ea0dc9b56fc704937f268c1`.
- `/EFI/UniXNU/Payloads/kernel.macho.trustcache` — 88,308 B, SHA-256
  `dc655bcb2ddfaea214f9ec83659b3fc8d8b658bafac2b5a004fb4179a25c89bf`.
- `/EFI/UniXNU/Payloads/scratch-data.img` — 1,159,296 B, SHA-256
  `71137c933ae5102e6270ee363d48b29f4182135b90fe4bb581d88c617a988950`, matching the
  manifest's preserved installation seed.
- `/EFI/UniXNU/unixnu.toml` — 379 B: timeout 3, default entry `xnu`, args `-v serial=3`.

### Prelink record

- `missing`: 28 owners, 311 targets, 479 sites.
- `stubbed`: 30 owners, 1913 targets, 2337 sites.
- `native_original_branches`: 0.
- These counts equal the board baseline in
  `scripts/policies/realme-neo7/prelink-regression.json`; the policy rejects any new gap.
  This is a packaging regression gate, not a runtime qualification.

## Earlier host checks

- `unixnu defconfig`, `unixnu status --json` and `unixnu tree` resolve the format 2 board,
  6 components, 101 patch entries, profile `ipados-27.0.1-24A446` and board
  `arch.page_size=16384`.
- `dtc` compiles `dts/realme-neo7.dts`; `scripts/prepare-boot-dtb.py` stages the stock
  vendor DTB at `build/realme-neo7/boot.dtb` (462,416 B, SHA-256 above).
- The memory-map host regeneration previously produced 103 entries with no overlaps; it is a
  host model only and has not been checked against a device run.

## What these checks prove and do not prove

- They prove that the Ubuntu 24.04 workflow built a self-consistent kernel, payload and boot
  image; all artifact hashes match the manifest and boot receipt; the boot header and payload
  FAT tree parse as expected; the kernel was built for 16 KiB CPU pages; and the image fits the
  declared 64 MiB budget.
- They do **not** prove that the image boots, that the prelink closure is complete, that the
  ADT matches this phone's memory map, or that UEFI reaches the screen/serial and hands off to
  DarwinBoot. `mapping_complete`, `loadable` and `runtime_qualified` are false in the prelink
  record and `hardware_tested` is false in `boot.json`.

## Remaining gates

- The source now sets `FD_BASE=0x42000000`, reserves BootShim Source `0x40000000+0x1EE5000`
  and moves UEFI Stack/DXE Heap to `0x42200000`/`0x42280000` for the embedded-payload image
  (`0x1EE4150` bytes at `0x40000000..0x41EE4150`). This layout is not rebuilt or
  device-validated, and the live firmware memory map and load window still need confirmation.
- `payload.adt.owned_memory_size` for this 16 GiB board and the root-match UUID are still
  pending (M3/M4). Do not copy rothko's 8 GiB values.
- `NativeMtkUfs`, SoftwareAES/RamBlock, display, input and GPU components are not selected yet
  (M4/M5). The first image has 479 unresolved closure sites and 2337 stubbed sites.
- The first boot is the owner's decision and must use `fastboot boot` only. Never flash a
  partition; `boot_a` and the v234 LK rollback remain untouched.

## Keep outside Git

IPSW files, kernelcache, root/userdata images, trust caches, firmware binaries, generated FDs,
logs and build output are not committed. Their hashes and paths belong here or in the project
documents under `/root/XNU/文档/`.
