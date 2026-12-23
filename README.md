# TWRP Device Tree For Redmi 15C 4G/Poco C85 4G (dew)

The build target is `twrp_dew-ap2a-eng`, with the tree placed at
`device/xiaomi/dew`. The source branch is TWRP `twrp-14.1`.
Lunch targets use the `<product>-<release>-<variant>` format; the release is
`ap2a`, as provided by the manifest's `android-14.0.0_r67` build/release config.
Recovery is configured for `vendor_boot` and uses the kernel from the existing
`boot` image. Building `vendorbootimage` does not require `prebuilt/kernel`.

Build from the TWRP source root:

```bash
# The minimal manifest removes asuite, but envsetup still lists its completion.
if [ ! -f tools/asuite/asuite.sh ]; then
    sed -i '\|^[[:space:]]*tools/asuite/asuite\.sh[[:space:]]*$|d' build/make/envsetup.sh
fi
source build/envsetup.sh
lunch twrp_dew-ap2a-eng
mka vendorbootimage
```

```
#
# Copyright (C) 2025 The Android Open Source Project
# Copyright (C) 2025 SebaUbuntu's TWRP device tree generator
#
# SPDX-License-Identifier: Apache-2.0
#
```
