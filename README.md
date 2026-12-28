# TWRP Device Tree For Redmi 15C 4G/Poco C85 4G (dew)

The build target is `twrp_dew-eng`, with the tree placed at `device/xiaomi/dew`.
The source branch is TWRP `twrp-12.1`.
Recovery is configured for `vendor_boot` and uses the kernel from the existing
`boot` image. Building `vendorbootimage` does not require `prebuilt/kernel`.
The platform ramdisk uses the fstab and signed modules from the installed dew
OS3.0.301.0.WBNIDXM vendor boot image. TWRP is a separate RECOVERY fragment.
Normal Android boot loads the platform fragment without TWRP's init or libraries.

Validate a built image with Python 3 and lz4 available.

```sh
python3 tools/validate_vendor_boot.py out/target/product/dew/vendor_boot.img
```

```
#
# Copyright (C) 2025 The Android Open Source Project
# Copyright (C) 2025 SebaUbuntu's TWRP device tree generator
#
# SPDX-License-Identifier: Apache-2.0
#
```
