<!--
Copyright (C) 2025 The Android Open Source Project
Copyright (C) 2025 SebaUbuntu's TWRP device tree generator
SPDX-License-Identifier: Apache-2.0
-->

# TWRP for Redmi 15C 4G / POCO C85 4G (dew)

Maintained by **Ditzzy**.

This device tree builds TWRP from the `twrp-12.1` branch for the `vendor_boot`
partition. It uses the kernel from the installed `boot` image and includes
stock ramdisk files and modules from OS3.0.301.0.WBNIDXM.

## Build for yourself

### 1. Prepare the build environment

The package commands below target Ubuntu 22.04 on an x86_64 host. Run the build
commands in Bash.

```bash
sudo apt-get update
sudo apt-get install -y \
    git-core gnupg flex bison build-essential zip curl \
    zlib1g-dev gcc-multilib g++-multilib libc6-dev-i386 \
    lib32z1-dev libxml2-utils xsltproc unzip python3 rsync \
    bc gperf libssl-dev libncurses-dev libncurses5 lz4 cpio
```

Install the Repo launcher and add it to the current shell's path.

```bash
mkdir -p "$HOME/.local/bin"
curl --fail --location https://storage.googleapis.com/git-repo-downloads/repo \
    --output "$HOME/.local/bin/repo"
chmod +x "$HOME/.local/bin/repo"
export PATH="$HOME/.local/bin:$PATH"
```

### 2. Download the TWRP sources

```bash
mkdir -p "$HOME/twrp-dew"
cd "$HOME/twrp-dew"
repo init -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_aosp.git -b twrp-12.1
repo sync -c --no-clone-bundle --no-tags -j2
```

### 3. Add the device tree

Run this from the TWRP source directory.

```bash
git clone --branch twrp-12.1 --single-branch \
    https://github.com/OhMyDitzzy/recovery_device_xiaomi_dew.git \
    device/xiaomi/dew
```

### 4. Build the vendor boot image

```bash
export ALLOW_MISSING_DEPENDENCIES=true
source build/envsetup.sh
lunch twrp_dew-eng
mka vendorbootimage
```

The image is written to `out/target/product/dew/vendor_boot.img`.

### 5. Validate the build

Run these checks from the TWRP source directory.

```bash
python3 device/xiaomi/dew/tools/validate_vendor_boot.py \
    out/target/product/dew/vendor_boot.img
python3 -B -m unittest discover -s device/xiaomi/dew/tools -p 'test_*.py'
```

The image validator checks the separate PLATFORM and RECOVERY fragments and
verifies that both preserve the shared stock first-stage files. Local tests
also cover the recovery USB configuration and CPU temperature setup.
These checks do not verify booting or hardware operation on the device.
