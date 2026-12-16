# dew bring-up reference

## Reference device

Read-only inspection on December 16, 2026:

| Item | Observed value |
| --- | --- |
| Device / model number | `dew` / `25078RA3EY` |
| Market name / hardware SKU | `REDMI 15C` / `p15ae` |
| Running firmware | `OS3.0.301.0.WBNIDXM`, Android 16 / SDK 36 |
| Vendor SDK / product first API level | 35 / 35 |
| Board platform / SoC property | `mt6768` / `MT6769` |
| Running kernel | `6.6.89-android15-8-g5a0ffb447c1d-ab13771415-4k` |
| Active slot / partition scheme | `_a` / Virtual A/B, dynamic partitions |
| CPU MIDR, cpu0 / cpu6 | `0x411fd050` / `0x413fd0a1` (Cortex-A55 / Cortex-A75) |
| Display mode / backlight maximum | `720x1600` / `4095` |
| CPU thermal sensor | `thermal_zone9` (`mtktscpu`) |
| USB controller | `musb-hdrc` |

The init library maps the observed `p15ae` SKU to Redmi 15C. Unverified SKUs
keep the configured product model; no POCO-specific SKU mapping is assumed.

## Recovery build API

The workflow uses TWRP `twrp-12.1`, whose platform SDK is 32.
`PRODUCT_SHIPPING_API_LEVEL` is set to 32 for this recovery build. The observed
stock product first API level remains 35, as recorded above.

With this source branch, leaving the recovery shipping API at 35 fails during
`dumpvars`: the build defaults `BOARD_SYSTEMSDK_VERSIONS` to platform SDK 32
and requires every SystemSDK version to be at least the product shipping API.
The branch's supported SystemSDK versions also stop at 32. This adjustment
resolves that configuration check; it does not establish compatibility with
Android 16 vendor services or data decryption.

A GNU Make check using the SDK rule sections and math helpers from
`TeamWin/android_build` revision `1b692e2248609f50a27c48cce53b7445cecdcfc5`
reproduced the reported failure with shipping API 35 and passed with 32.
Forcing SystemSDK 35 was also rejected by the supported-version guard.
This checks those rules in isolation; full `dumpvars` and an image build are
still pending.

## Image and partition observations

`boot_a`, `vendor_boot_a`, `init_boot_a`, and `dtbo_a` were copied into
`../dew-reference/OS3.0.301.0.WBNIDXM-slot-a/`, outside this repository, with
SHA-256 checksums in `SHA256SUMS`. Images were unpacked with AOSP
`unpack_bootimg.py`. No partition was written, erased, or flashed.

These are installed images, not verified stock firmware. The device has
KernelSU, and `vendor_boot_a` contains OrangeFox (`fox_dew-eng`, build date
October 19, 2025) with recovery modules reporting kernel `6.6.58`. Its old
recovery fstab incorrectly describes `/metadata` as ext4, so it is not used
as the filesystem authority.

The captured headers report version 4, 4096-byte vendor boot pages,
`bootopt=64S3,32N2,64N2`, kernel address `0x40080000`, ramdisk address
`0x47c80000`, and tags/DTB address `0x4bc80000`. `boot_a` has a kernel and
no ramdisk; `init_boot_a` has the generic ramdisk. The installed vendor boot
has platform and recovery ramdisk fragments (types 1 and 2).

`prebuilt/dtb.img`, updated in commit `21bb8d3`, is byte-for-byte identical
to the DTB extracted from that installed `vendor_boot_a` (147602 bytes,
SHA-256 `be0f049a55a52689feac66cc84f3904fc66526a6dc067975a129c1a6eddbf4f2`).
This establishes its source; compatibility with a new recovery image still
requires a boot test.

| Partition | Size in bytes |
| --- | ---: |
| `boot_a`, `boot_b` | 67108864 each |
| `vendor_boot_a`, `vendor_boot_b` | 67108864 each |
| `init_boot_a`, `init_boot_b` | 8388608 each |
| `dtbo_a`, `dtbo_b` | 8388608 each |
| `super` | 9663676416 |
| `main_a`, `main_b` maximum group size | 9653190656 each |

`lpdump` reports `system`, `system_ext`, `product`, `vendor`, `mi_ext`,
`system_dlkm`, `vendor_dlkm`, and `odm_dlkm` in the main groups. The mounted
filesystems and `/vendor/etc/fstab.mt6768` confirm EROFS for these logical
partitions, F2FS for `/metadata` and `/data`, and ext4 for the rescue/cache
partition. The stock data policy is
`aes-256-xts:aes-256-cts:v2`, with keys under
`/metadata/vold/metadata_encryption`.

The recovery fstabs use the verified partition names and mount `mi_ext`
directly at `/mi_ext`. Android app overlays and stock legacy raw-partition
aliases are omitted. The first-stage fstab retains the vendor EROFS/ext4
fallback pairs. Raw A/B entries use `slotselect`, not a fixed slot.

## Kernel handling for vendor_boot

Recovery uses the kernel from the existing `boot` image. The `vendor_boot`
image contains ramdisks and the DTB, without embedding a separate kernel.
`TARGET_NO_KERNEL := true` skips building or copying a kernel; the inherited
`TARGET_PREBUILT_KERNEL` reference to a nonexistent file has been removed.

The following TeamWin `android-12.1` sources were checked:

- `TeamWin/android_build`, revision
  `1b692e2248609f50a27c48cce53b7445cecdcfc5`: `core/board_config.mk` keeps
  recovery resources and vendor boot enabled, and `core/Makefile` defines
  the vendor boot recipe without a kernel dependency.
- `TeamWin/android_vendor_twrp`, revision
  `664ac3aa7a569d28d902734c741a629a59bab32d`: `build/tasks/kernel.mk` skips
  kernel build/prebuilt checks when `TARGET_NO_KERNEL` is true.

A GNU Make dry run using the relevant upstream rule sections and the complete
upstream kernel task file passed with this BoardConfig. Host tools and unrelated
build helpers were stubbed. The kernel target was empty, recovery and vendor
boot stayed enabled, and the image recipe had no kernel input. A control run
with `TARGET_NO_KERNEL=false` triggered the upstream kernel configuration error.
This checks those rules in isolation; a complete Android/TWRP build and boot
test are still pending.

## Validation for the initial port

- Clang C++17 syntax check with `-Wall -Wextra -Werror`, using AOSP Android 12
  libbase headers and Termux's Bionic headers.
- Isolated init-library behavior checks with mocked property storage: verified
  SKU, unknown SKU, missing SKU/model, and repeated property updates.
- GNU Make parsing of the product and board files, plus comparisons with the
  captured image headers, sizes, `lpdump`, physical partition names, and vendor
  filesystem/encryption settings. Android build inheritance is not exercised.
- `git diff --check`. A complete Android/TWRP build is still pending.

## Remaining work

- Replace the inherited kernel 5.10 modules and panel/touch firmware with
  matching dew files. The installed OrangeFox modules also need compatibility
  checks against the kernel in the existing `boot` image.
- Migrate the inherited Keymaster 4.1 / HIDL Gatekeeper recovery services and
  blobs. The running vendor instead provides Beanpod KeyMint 3.0 and AIDL
  Gatekeeper; changing service names alone is insufficient.
- Review boot-control, health, vibrator, USB, and preloader helper integration
  against dew and the selected TWRP source branch.
- Validate a complete `vendorbootimage` build, recovery boot, touch, storage,
  USB, and Android 16 data decryption. None of these is established by the
  initial configuration port.
