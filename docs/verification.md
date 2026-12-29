# Verification record

**State (2026-12-29, pending CI/device test):** the device repository carries the
software IOAESAccelerator port from the dting 24B156 bring-up:

- `drivers/NativeAES/OriginalAESABI27.h`, `NativeAES27.cpp`, `NativeAESProbe27.cpp`
  and `configs/software-aes-24B156.json` (kernelcache `f6f31ac4...`, collection
  slide `0x1f000000000`, vtable `0xfffffe00082f3f80`, instance size `0x120`,
  181 slots) are copied from dting commit `54b7cd5` and kept with their SPDX
  headers.
- `scripts/build-native-aes.py` compiles both sources with the XNU
  `IOPlatformExpert.cpp` compile record, binds the original
  IOCryptoAcceleratorFamily methods and vtable from the ABI fixture, defers the
  C++ metaclass constructor, and writes `build/native-aes/libNativeAES.a`.
  `configs/realme-neo7_defconfig` force-loads it through
  `CONFIG_XNU_EXTRA_LD_ARCHIVES`; `CONFIG_XNU_NATIVE_AES` stays unset because
  the UniXNU SoftwareAES component binds the 24A446 layout.
- LLVM: the standalone 19.1.7 download stays for llvm-nm/llvm-ar (official
  LLVM 20+ ships only macOS-ARM64, and the
  `sctg-development/macos-x86_64-toolchain` archive carries only
  libclang/libLLVM with no `bin/`). `build-native-aes.py` now prefers Xcode
  26.6's own `llvm-objcopy` (LLVM 21, found through `xcrun --find`) for the
  Mach-O `--remove-section`/`--globalize-symbol` edit and falls back to the
  direct object edit when the tool is missing or rejects the options.
- Run `52519510442` reached `archive-10-build-fileset-reference` and failed in
  the RELEASE fileset reference link: `_realme_native_aes_probe` was undefined
  (referenced through the ptrauth `auth_ptr` of the `if (&...)` guard) because
  that reference build links without the driver archive. The startup and
  `bsd_autoconf` calls are now inside `#if DEVELOPMENT || DEBUG`, as the dting
  late probe is; the DEVELOPMENT kernel links the force-loaded archive, so the
  probe still runs there.
- Run `52492410647` attempt 2 failed in `archive-09-build-native-aes`: the CI's
  LLVM 19.1.7 `llvm-objcopy` rejects `--remove-section`/`--globalize-symbol` for
  Mach-O (both C++ sources had compiled). The script now zeroes the
  `__DATA,__mod_init_func` section and sets `N_EXT` on
  `__GLOBAL__sub_I_NativeAES27.cpp` with a direct Mach-O edit, which
  `NativeAESProbe27.cpp` calls through its asm label; the edit was checked on a
  synthetic arm64 object. `OSlibkernInit()` runs the kernel's own
  `__mod_init_func` entries, so leaving that pointer would register the
  metaclass before IOCryptoAcceleratorFamily exists.
- `patches/xnu/realme-neo7-native-aes.patch` (post-series) starts the probe
  thread right after `machine_lockdown()` and before `PE_lockdown_iokit()`, with
  a `bsd_autoconf()` retry. The probe loads
  `com.apple.iokit.IOCryptoAcceleratorFamily` with bounded retries and registers
  `NativeAES` on `IOResources`.
- The 2026-12-29 `pmsg-ramoops-0` (8,193 B, SHA-256 `c10f8ee0...`) passes
  corecrypto and iBoot and stops after the AppleImage4 magazine nonce-slot
  failures with no AMFI or `bsd_init` output. UniXNU's security guide states
  AppleImage4 waits for an `IOAESAccelerator` service during boot; this port
  targets that wait.
- The patch applies on a local replay of the full arch/soc/device/OS/post
  series (including the CI-added `zzz-boot-progress.patch`). The build script is
  macOS-only and has not been run here; no new CI run or hardware result is
  claimed in this section yet.

**State (2026-12-28, pending CI/device test):** the device repository carries three
post-OS XNU patches for the realme Neo7 UniXNU route:

- `realme-neo7-console-display.patch` (commit `3e24d2f`): early
  `PE_create_console()` video-console acquire, static BSS glyph grid, inherited
  MT6989 CMD-mode DSI present with L0->L1 mirror and watchdog pet.
- `realme-neo7-bootlog-logblock.patch` (commit `e117ed3`): `NativeMtkUfs`
  validates the SHNGROOT manifest `Log` region (32 MiB at partition block
  16,777,472; absolute LBA 119,648,512), allows only that window to be written,
  exports `native_ufs_log_open/write/sync/panic`, and a kernel writer stores
  `SHLOG001` v5 header/message-ring/text slots/panic state 5. Decode with
  `scripts/read-xnu-bootlog.py`.
- `realme-neo7-early-irq-gic-handoff.patch` (commit `5364d1f`): clears firmware
  `ICC_IGRPEN1_EL1` after `PE_init_cpu()` before `fiq_context_init(TRUE)`,
  guards `sleh_irq()` against a NULL `interrupt_handler` with an explicit panic
  that prints HPPIR1/IGRPEN1/SRE/CNTV_CTL, and logs handler installation.

All three patches apply cleanly on a local replay of the full arch/device/OS
patch series; the bootlog module was exercised with a host harness and decoded
by both `read-sheng-log.py` and `scripts/read-xnu-bootlog.py`. No new CI run or
hardware boot result is claimed in this section yet.


**State (2026-12-25):** macOS 26-intel package run `51776884073` completed the v8 image from
device `7e2b4baf9b762c2711167d5b263d791964507a9b` and UEFI
`e52c6dd3b3a9c347f7d034f13919090535042df6`. The v8 UEFI change moves the Android kernel copy
and D/I cache maintenance before `ExitBootServices`, adds the pre-EBS
`AndroidBoot: image copied to ...` checkpoint, and leaves only the Android pmsg boundary,
`MemoryFence()` and `SMC 0xC2000115` after EBS. The host verifier exits 0 with `OK`,
missing=2, stubbed=25 and empty corecrypto missing:

| Output | Size | SHA-256 |
| --- | ---: | --- |
| `boot.img` | 46,170,112 B | `a007bc5ad492fa08c68581eadf9041e1791e8f91cce6ded16b9e1a627a14ed66` |
| `kernel.macho` | 95,764,480 B | `0dafa07fad44bea6a50c289ae2e66a9d8c118cfc26000374bee98290f3ede6c4` |
| `payload.img` | 201,326,592 B | `d4daa4d268b2a65d7b33f8d7c54fc6bf50948ed5aea61ce62e689505bc018850` |

The boot image is retained as `/mnt/DSH-GO/XNU/XNU-boot-unixnu-v8.img`; v7 was removed from
`/mnt` and its backup remains at `/root/XNU/work/ci-run-51754627321/boot/boot.img`. The v8 FD
extracted from the boot image is `fc7e2665cbad57bc9651c984a2d3b7850049419157aa6f7efbb1c8bef1aaeb3c`
(the independent `uefi-fd` run `51773389853` produced
`c7d9bbd2d82d301e44b1c7be51b3de3225c66cad8fbf7cc2958e0c47c0c52a96`; the package job rebuilds
EDK2, whose output is not byte-reproducible). Decompressing the packaged FVMAIN contains the
wide AndroidBoot image-copied string and no old `K70U_UEFI_PSTORE_BEGIN`.

The supplied `/root/XNU/log/pmsg-ramoops-0` (23,467 B, SHA-256
`593477664059dd9926d31a0394ecb08cf0c9b9b32c1e81917c9084add18229c7`) has no
`==UNXNU-PMSG-ANDROID-BEGIN==`; it shows XNU passing `corecrypto_kext_start` followed by a
`Kernel data abort` at `pc 0xfffffff00b401db4`. It is not evidence that the Android handoff
ran, and v8 has **not** been hardware-booted. No UFS or partition was written.

**Earlier state (2026-12-24, superseded):** Ubuntu 24.04 CI run `51499471332` rebuilt the full UniXNU package for
realme Neo7 after moving `FD_BASE` past the embedded payload: XNU kernel, payload, 2 MiB UEFI FD
and Android boot v4 `boot.img`. The artifacts were downloaded and checked on the host, including
the BootShim `text_offset` and the memory-map descriptors inside the extracted FD. No device run
has happened and no hardware boot is claimed. Run `51465075264` is superseded; it used the old
`FD_BASE=0x40400000`. The retained boot outputs are
`/mnt/DSH-GO/XNU/XNU-boot-unixnu-51499471332.img` and the same-name `.json`; temporary CI
downloads and extraction artifacts were deleted.

**Build revisions:** device `f526058c80d2f1a2180e5ed79b0cde8aeea2453f`,
UEFI `4830e304cd097baf77294a1630f750abfe3863c5`, UniXNU
`484b8a6c688ff05271750ee98a81ebfb4a422453`, XNU feed
`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.

## Full CI package (2026-12-24, Ubuntu 24.04)

Run `51499471332` (`package-linux`, `main`) resolved 6 components and 101 XNU patch entries and
completed these stages: kernel, prelink, UniXNU package, payload, firmware, boot image and
manifest verify. The `linux-images-27` artifact was downloaded to
`/root/XNU/work/ci/run-51499471332-artifacts` and every output hash was recomputed; after
verification the boot outputs were retained at `/mnt/DSH-GO/XNU/` and the temporary download
was removed.
`python3 scripts/verify-boot-artifact.py <artifact-dir>` checks the boot header, the BootShim
`text_offset` (default `0x42000000`), the embedded payload FAT tree and every receipt hash.

| Output | Size | SHA-256 | Checks |
| --- | ---: | --- | --- |
| `kernel.macho` | 95,158,272 B | `da4d71d01f35f6a6277e8936a2afb41ebc478f4082bf2b0853f4e19e558b5055` | MH_FILESET; `page_size=16384`; `collection_slide=0x1f000000000`; prelink record `mapping_complete=false`, `loadable=false`, `runtime_qualified=false` |
| `payload.img` | 201,326,592 B | `9d33e5a087205ff1c211cea08604e30fa2e53d32a691ffd9fe0651b2a22845ab` | 192 MiB FAT32, label `UNIXNU`; contains `kernel.macho` with the same hash as above |
| `boot.img` | 30,863,360 B | `b93a5799ac1b848c4489c99d90d74f10e71acca8fc878ff9b1f41ced0fe38cc6` | Android boot v4; header 1584 B; kernel field 30,852,777 B; ramdisk slot 0 B; `text_offset=0x42000000`; `image_size=0x1EE4150`; `hardware_tested=false` |

### boot.img

- `boot.img` is 30,863,360 B = **45.99%** of the 64 MiB `boot_a` limit (67,108,864 B).
- Header: `ANDROID!`, `header_version=4`, `header_size=1584`, `signature_size=4096`,
  `kernel_size=30,852,777`, `ramdisk_size=0`, page size 4096.
- The kernel field is a gzip stream of 30,390,361 B followed by a 462,416 B appended DTB.
  The DTB SHA-256 `9fe08517b8ef26752c70b1214499f182e55faf9809e564c715506873dd9511c3`
  matches `boot.json` and the preflight `boot-vendor.dtb` copy.
- Decompressing the kernel field gives 32,391,504 B (`0x1EE4150`):
  **336 B BootShim + 2,097,152 B UEFI FD + 30,294,016 B encoded (uefi-chunks) payload**.
  `UNXNFAT1` starts at offset 2,097,488 (`0x40200150`); the encoded payload ends at
  `0x41EE4150`. It decodes to the 192 MiB `payload.img`; the board limit `ramdisk_max_bytes`
  is 67,108,864 B.
- The BootShim ARM64 header has `text_offset=0x42000000`, `image_size=0x1EE4150` and the
  `ARM\x64` magic. `text_offset` is the `FD_BASE` load address, so the FD no longer overlaps
  the embedded payload.
- `boot.json` reports `kernel_sha256=f2a8a5ed...` (SHA-256 of the 30,852,777 B kernel field),
  `fd_sha256=selected_fd_sha256=1a02716e9aaf210f87165d546bec4253139442c20029be7fa65a679d637b4a72`,
  `image_sha256` equal to the file hash above, and `image_bytes=30,863,360`.
- The boot image header command line is empty; the kernel arguments live in the payload's
  `/EFI/UniXNU/unixnu.toml` as `args = "-v serial=3"`.

### UEFI FD and memory map

- The FD was extracted from `combined[336:336+2,097,152]` to
  `work/ci/fd-51499471332/SILICIUM_UEFI.fd` during verification (temporary; deleted after
  checking); its SHA-256
  `1a02716e9aaf210f87165d546bec4253139442c20029be7fa65a679d637b4a72` matches `boot.json`.
- The built FD contains the strings `BootShim Source`, `Free 01`, `UEFI Stack`, `DXE Heap`
  and `Payload Mailbox`, and one each of the descriptor `(base, size)` pairs
  `(0x40000000, 0x1EE5000)` (BootShim Source, Reserved), `(0x42000000, 0x200000)` (UEFI FD),
  `(0x42200000, 0x40000)` (UEFI Stack) and `(0x42280000, 0x1000000)` (DXE Heap). None of the
  old pairs `(0x40000000, 0x201000)`, `(0x40400000, 0x200000)` or `(0x40600000, 0x40000)`
  is present. This confirms that the regenerated `MemoryMapLib.c` was compiled into this FD.
- The generated `MemoryMapLib.c` has 103 entries (48 live reserved, 34 free spans, 14 MMIO and
  the handoff ranges); its 89 `AddMem` ranges are sorted, non-overlapping and 4 KiB aligned
  (host generator check). This is a host model only, not a device memory-map reading.

### payload.img

- 201,326,592 B FAT32 (volume label `UNIXNU`), 192 MiB, 393,216 sectors.
- `/EFI/UniXNU/Payloads/kernel.macho` — 95,158,272 B, SHA-256 equal to the standalone artifact.
- `/EFI/UniXNU/Payloads/kernel.macho.adt` — 13,544 B, SHA-256
  `e64723382369b07f158a9a3a5a02831155963e278d1991d0aa98cf0adefd1090`.
- `/EFI/UniXNU/Payloads/kernel.macho.trustcache` — 88,308 B, SHA-256
  `dc655bcb2ddfaea214f9ec83659b3fc8d8b658bafac2b5a004fb4179a25c89bf`.
- `/EFI/UniXNU/Payloads/scratch-data.img` — 1,159,296 B, SHA-256
  `71137c933ae5102e6270ee363d48b29f4182135b90fe4bb581d88c617a988950`, matching the
  manifest's preserved installation seed.
- `/EFI/UniXNU/unixnu.toml` — 379 B, SHA-256
  `380ac8db7f5093e88b0730abf5db83ed4f177b39d8d1b94c964a0881c44f3190`: timeout 3, default
  entry `xnu`, args `-v serial=3`.
- The ADT `random-seed` bytes differ between runs, so `kernel.macho`/`payload.img` hashes
  differ from run `51465075264` even though sizes and prelink counts are unchanged. The
  trustcache and scratch-data hashes are unchanged. Use the hashes in this record for this run.

### Prelink record

- `missing`: 28 owners, 311 targets, 479 sites.
- `stubbed`: 30 owners, 1913 targets, 2337 sites.
- `native_original_branches`: 0.
- These counts equal the board baseline in
  `scripts/policies/realme-neo7/prelink-regression.json`; the policy rejects any new gap.
  This is a packaging regression gate, not a runtime qualification.

## Earlier run (superseded)

Run `51465075264` (device `f1a590d`, UEFI `8bf1738d57`) built the first complete package:
`boot.img` `ca148c9125797c1f6d5dc02da463969f1eb66c71dccfcec3abbfcdb85711571b`,
`kernel.macho` `c69a1b942e0c8189f3ef096e18053fcc17149a37607078f680398c2f8c66ed06`,
`payload.img` `2cff31ceaf9babdc5a433c94a04287f3d073c38b606ce3b1224316d4b7d6000b`, FD
`56c4f5950c5a9b677c586c29ac812d6d1f384ce4c766fd1e0cfc56b1b56b504a`. Its BootShim
`text_offset` was `0x40400000` (inside the payload), so it is kept only as history and must
not be used for a device boot. `verify-boot-artifact.py --fd-base 0x40400000` still accepts it.

## Earlier host checks

- `unixnu defconfig`, `unixnu status --json` and `unixnu tree` resolve the format 2 board,
  6 components, 101 patch entries, profile `ipados-27.0.1-24A446` and board
  `arch.page_size=16384`.
- `dtc` compiles `dts/realme-neo7.dts`; `scripts/prepare-boot-dtb.py` stages the stock
  vendor DTB at `build/realme-neo7/boot.dtb` (462,416 B, SHA-256 above).
- `scripts/verify-boot-artifact.py` now rejects a boot image whose BootShim `text_offset`
  differs from `--fd-base` (default `0x42000000`); it passed run `51499471332` with the
  default and run `51465075264` only with `--fd-base 0x40400000`.

## What these checks prove and do not prove

- They prove that the Ubuntu 24.04 workflow built a self-consistent kernel, payload, UEFI FD
  and boot image; all artifact hashes match the manifest and boot receipt; the boot header,
  gzip stream, DTB, BootShim header, FD and payload FAT tree parse as expected; the FD
  carries the regenerated memory-map entries; the kernel was built for 16 KiB CPU pages; and
  the image fits the declared 64 MiB budget.
- They do **not** prove that the image boots, that the prelink closure is complete, that the
  ADT matches this phone's live memory map, or that UEFI reaches the screen/serial and hands
  off to DarwinBoot. `mapping_complete`, `loadable` and `runtime_qualified` are false in the
  prelink record and `hardware_tested` is false in `boot.json`.

## Remaining gates

- The rebuilt image's `FD_BASE=0x42000000`/`text_offset`, `image_size=0x1EE4150`, BootShim
  Source reservation `0x40000000+0x1EE5000`, UEFI Stack `0x42200000+0x40000` and DXE Heap
  `0x42280000+0x1000000` are host-verified inside the FD. The live firmware memory map, the
  gzip kernel path in the device ABL, and the load window still need the first device run.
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
