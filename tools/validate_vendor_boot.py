#!/usr/bin/env python3
"""Check dew's vendor ramdisks and their shared first-stage boot files."""

import argparse
import gzip
from pathlib import Path
import stat
import struct
import subprocess


def align(value, page_size):
    return (value + page_size - 1) // page_size * page_size


def read_cpio(blob):
    if blob.startswith(b'\x1f\x8b'):
        blob = gzip.decompress(blob)
    elif blob.startswith((b'\x02\x21\x4c\x18', b'\x04\x22\x4d\x18')):
        blob = subprocess.run(['lz4', '-dc'], input=blob, check=True,
                              stdout=subprocess.PIPE).stdout
    files = {}
    pos = 0
    while pos < len(blob):
        # Android ramdisks may concatenate aligned newc archives.
        while pos < len(blob) and blob[pos] == 0:
            pos += 1
        if pos == len(blob):
            break
        if blob[pos:pos + 6] not in (b'070701', b'070702'):
            raise ValueError('Invalid newc header')
        fields = [int(blob[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        mode, size, length = fields[1], fields[6], fields[11]
        name = blob[pos + 110:pos + 110 + length - 1].decode().removeprefix('./')
        pos = align(pos + 110 + length, 4)
        data = blob[pos:pos + size]
        if len(data) != size:
            raise ValueError('Truncated newc entry')
        pos = align(pos + size, 4)
        if name != 'TRAILER!!!' and (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
            files[name] = data
    return files


def validate_first_stage_fstab(files):
    name = 'first_stage_ramdisk/fstab.mt6768'
    entries = {}
    for line in files.get(name, b'').decode().splitlines():
        fields = line.split()
        if len(fields) >= 5 and not line.lstrip().startswith('#'):
            entries[fields[0]] = fields
    # Android creates only the required device nodes before verifying system.
    # These raw entries request boot_a/b and the chained vbmeta device nodes.
    for partition in ('boot', 'vbmeta_vendor', 'vbmeta_system'):
        source = '/dev/block/by-name/' + partition
        entry = entries.get(source)
        if (entry is None or entry[2] != 'emmc' or
                not {'first_stage_mount', 'slotselect'} <= set(entry[4].split(','))):
            raise ValueError('Missing first-stage raw partition entry - ' + partition)


def validate_shared_files(normal, recovery, platform_dir):
    expected = sorted(path for path in platform_dir.rglob('*') if path.is_file())
    if not expected:
        raise ValueError('Platform source directory is empty')
    for path in expected:
        name = path.relative_to(platform_dir).as_posix()
        data = path.read_bytes()
        if normal.get(name) != data:
            raise ValueError('Platform file missing or changed - ' + name)
        if recovery.get(name) != data:
            raise ValueError('Recovery file missing or conflicts with platform - ' + name)
    validate_first_stage_fstab(normal)
    validate_first_stage_fstab(recovery)
    return len(expected)


def validate(image, platform_dir):
    blob = image.read_bytes()
    if blob[:8] != b'VNDRBOOT' or len(blob) != 67108864:
        raise ValueError('Expected a 64 MiB vendor_boot image')
    version, page_size = struct.unpack_from('<II', blob, 8)
    if version != 4 or page_size != 4096:
        raise ValueError('Expected header v4 with 4096-byte pages')
    ramdisk_size = struct.unpack_from('<I', blob, 24)[0]
    header_size, dtb_size = struct.unpack_from('<II', blob, 2096)
    table_size, count, entry_size = struct.unpack_from('<III', blob, 2112)
    start = align(header_size, page_size)
    table = start + align(ramdisk_size, page_size) + align(dtb_size, page_size)
    if entry_size < 108 or table_size != count * entry_size:
        raise ValueError('Invalid vendor ramdisk table')
    normal, recovery = {}, {}
    types = []
    for index in range(count):
        size, offset, kind, name = struct.unpack_from(
            '<III32s', blob, table + index * entry_size)
        name = name.split(b'\0', 1)[0].decode()
        if offset + size > ramdisk_size:
            raise ValueError('Ramdisk entry exceeds vendor ramdisk region')
        types.append(kind)
        if kind == 2 and name != 'recovery':
            raise ValueError('RECOVERY fragment must be named recovery')
        if kind not in (0, 1, 2, 3):
            raise ValueError('Unknown vendor ramdisk type')
        files = read_cpio(blob[start + offset:start + offset + size])
        (recovery if kind == 2 else normal).update(files)
    if 1 not in types or 2 not in types:
        raise ValueError('Missing separate PLATFORM and RECOVERY fragments')
    for name in normal:
        if name in ('init', 'system/bin/init', 'system/bin/recovery') or name.startswith('init.recovery.'):
            raise ValueError('Recovery payload appears in normal boot ramdisk')
    if 'system/bin/recovery' not in recovery:
        raise ValueError('TWRP binary missing from RECOVERY fragment')
    count = validate_shared_files(normal, recovery, platform_dir)
    print(f'Valid vendor_boot v4, separate PLATFORM/RECOVERY, {count} stock files shared unchanged')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--platform-dir', type=Path, default=
                        Path(__file__).resolve().parents[1] / 'prebuilt/vendor_ramdisk')
    args = parser.parse_args()
    try:
        validate(args.image, args.platform_dir)
    except (ValueError, OSError, struct.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Invalid vendor_boot - {exc}\n')


if __name__ == '__main__':
    main()
