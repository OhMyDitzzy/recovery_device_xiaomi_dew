"""Regression tests for dew's shared platform/recovery boot files."""

import contextlib
import gzip
import io
from pathlib import Path
import stat
import struct
import tempfile
import unittest

import validate_vendor_boot as validator


FSTAB_NAME = 'first_stage_ramdisk/fstab.mt6768'
MODULE_NAME = 'lib/modules/example.ko'
FSTAB = b''.join(
    (f'/dev/block/by-name/{name} /{name} emmc defaults '
     'first_stage_mount,nofail,slotselect\n').encode()
    for name in ('boot', 'vbmeta_vendor', 'vbmeta_system'))


def newc(entries):
    blob = bytearray()
    for name, mode, data in [*entries, ('TRAILER!!!', 0, b'')]:
        encoded_name = name.encode() + b'\0'
        fields = (0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(encoded_name), 0)
        blob.extend(b'070701' + ''.join(f'{value:08x}' for value in fields).encode())
        blob.extend(encoded_name)
        blob.extend(b'\0' * (-len(blob) % 4))
        blob.extend(data)
        blob.extend(b'\0' * (-len(blob) % 4))
    return bytes(blob)


class SharedFilesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'platform'
        self.files = {FSTAB_NAME: FSTAB, MODULE_NAME: b'stock module'}
        for name, data in self.files.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

    def test_shared_stock_files(self):
        self.assertEqual(validator.validate_shared_files(
            self.files, self.files, self.root), 2)

    def test_recovery_fstab_conflict(self):
        recovery = {**self.files, FSTAB_NAME: b'system /system erofs ro first_stage_mount\n'}
        with self.assertRaisesRegex(ValueError, 'Recovery file.*fstab'):
            validator.validate_shared_files(self.files, recovery, self.root)

    def test_recovery_module_conflict(self):
        recovery = {**self.files, MODULE_NAME: b'old module'}
        with self.assertRaisesRegex(ValueError, 'Recovery file.*example.ko'):
            validator.validate_shared_files(self.files, recovery, self.root)

    def test_missing_recovery_file(self):
        with self.assertRaisesRegex(ValueError, 'Recovery file'):
            validator.validate_shared_files(self.files, {}, self.root)

    def test_platform_file_conflict(self):
        with self.assertRaisesRegex(ValueError, 'Platform file'):
            validator.validate_shared_files({}, self.files, self.root)

    def test_empty_platform_source(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaisesRegex(ValueError, 'source directory is empty'):
                validator.validate_shared_files({}, {}, Path(empty))

    def test_raw_partitions_needed_before_avb(self):
        for name in ('boot', 'vbmeta_vendor', 'vbmeta_system'):
            with self.subTest(partition=name):
                fstab = b'\n'.join(line for line in FSTAB.splitlines()
                                   if not line.startswith(f'/dev/block/by-name/{name} '.encode()))
                with self.assertRaisesRegex(ValueError, name):
                    validator.validate_first_stage_fstab({FSTAB_NAME: fstab})

    def test_raw_partition_flags_and_type(self):
        for old, new in ((b'first_stage_mount,', b''),
                         (b',slotselect', b''), (b' emmc ', b' ext4 ')):
            with self.subTest(removed=old):
                with self.assertRaisesRegex(ValueError, 'first-stage raw partition'):
                    validator.validate_first_stage_fstab({FSTAB_NAME: FSTAB.replace(old, new)})

    def make_image(self, recovery, normal=None):
        normal = self.files if normal is None else normal
        archives = [newc([(name, stat.S_IFREG | 0o644, data)
                          for name, data in files.items()])
                    for files in (normal, recovery)]
        ramdisk = b''.join(archives)
        header = bytearray(2128)
        header[:8] = b'VNDRBOOT'
        struct.pack_into('<II', header, 8, 4, 4096)
        struct.pack_into('<I', header, 24, len(ramdisk))
        struct.pack_into('<II', header, 2096, len(header), 0)
        struct.pack_into('<III', header, 2112, 216, 2, 108)
        table = bytearray(216)
        struct.pack_into('<III32s', table, 0, len(archives[0]), 0, 1, b'')
        struct.pack_into('<III32s', table, 108, len(archives[1]), len(archives[0]), 2, b'recovery')
        image = Path(self.temp.name) / 'vendor_boot.img'
        with image.open('wb') as output:
            output.write(header)
            output.seek(4096)
            output.write(ramdisk)
            output.seek(4096 + validator.align(len(ramdisk), 4096))
            output.write(table)
            output.truncate(67108864)
        return image

    def test_complete_image(self):
        recovery = {**self.files, 'system/bin/recovery': b'twrp'}
        with contextlib.redirect_stdout(io.StringIO()):
            validator.validate(self.make_image(recovery), self.root)

    def test_image_with_original_bootloop_fstab(self):
        recovery = {**self.files, 'system/bin/recovery': b'twrp', FSTAB_NAME: b''}
        with self.assertRaisesRegex(ValueError, 'Recovery file.*fstab'):
            validator.validate(self.make_image(recovery), self.root)

    def test_normal_boot_has_no_recovery_init(self):
        normal = {**self.files, 'init': b'/system/bin/init'}
        recovery = {**self.files, 'system/bin/recovery': b'twrp'}
        with self.assertRaisesRegex(ValueError, 'Recovery payload'):
            validator.validate(self.make_image(recovery, normal), self.root)


class CpioTests(unittest.TestCase):
    def test_regular_files_and_symlinks(self):
        archive = newc([('fstab', stat.S_IFREG | 0o644, b'stock'),
                        ('init', stat.S_IFLNK | 0o777, b'/system/bin/init')])
        self.assertEqual(validator.read_cpio(archive),
                         {'fstab': b'stock', 'init': b'/system/bin/init'})

    def test_gzip_and_concatenated_archives(self):
        first = newc([('fstab', stat.S_IFREG | 0o644, b'stock')])
        second = newc([('fstab', stat.S_IFREG | 0o644, b'overwritten')])
        self.assertEqual(validator.read_cpio(gzip.compress(first + second)),
                         {'fstab': b'overwritten'})


if __name__ == '__main__':
    unittest.main()
