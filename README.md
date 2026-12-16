# TWRP Device Tree For Redmi 15C 4G/Poco C85 4G (dew)

Initial configuration port from the Redmi 14C tree. The build target is
`twrp_dew-eng`, with the tree placed at `device/xiaomi/dew`.
Recovery is configured for `vendor_boot` and uses the kernel from the existing
`boot` image. Building `vendorbootimage` does not require `prebuilt/kernel`.

The included DTB matches the captured dew `vendor_boot_a` containing OrangeFox.
The inherited modules and vendor services still need adaptation before a boot
test. Current progress and device evidence are recorded in
[the bring-up notes](docs/dew-bringup.md).

```
#
# Copyright (C) 2025 The Android Open Source Project
# Copyright (C) 2025 SebaUbuntu's TWRP device tree generator
#
# SPDX-License-Identifier: Apache-2.0
#
```
