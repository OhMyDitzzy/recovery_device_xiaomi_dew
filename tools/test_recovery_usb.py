"""Regression checks for dew's recovery MTP and ADB configuration."""

from itertools import product
from pathlib import Path
import shlex
import unittest


USB_RC = Path(__file__).resolve().parents[1] / 'recovery/root/init.recovery.usb.rc'
GADGET = '/config/usb_gadget/g1'
MTP_READY = 'sys.usb.ffs.mtp.ready'
ADB_READY = 'sys.usb.ffs.ready'


def read_actions():
    actions = []
    for line in USB_RC.read_text().splitlines():
        tokens = shlex.split(line, comments=True)
        if not tokens:
            continue
        if tokens[0] == 'on':
            actions.append((tokens[1:], []))
        else:
            actions[-1][1].append(tokens)
    return actions


class RecoveryUsbTests(unittest.TestCase):
    def setUp(self):
        self.actions = read_actions()

    def binding_action(self, mode):
        matches = [(trigger, commands) for trigger, commands in self.actions
                   if f'property:sys.usb.config={mode}' in trigger
                   and ['write', f'{GADGET}/UDC', '${sys.usb.controller}'] in commands]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def test_mtp_functionfs_is_mounted_during_fs(self):
        commands = [command for trigger, body in self.actions
                    if trigger == ['fs'] for command in body]
        mkdir = ['mkdir', '/dev/usb-ffs/mtp', '0770', 'root', 'root']
        mount = ['mount', 'functionfs', 'mtp', '/dev/usb-ffs/mtp',
                 'rmode=0770,fmode=0660']
        self.assertIn(mkdir, commands)
        self.assertIn(mount, commands)
        self.assertLess(commands.index(mkdir), commands.index(mount))
        self.assertLess(commands.index(['mkdir', f'{GADGET}/functions/ffs.mtp']),
                        commands.index(mount))

    def test_init_leaves_mtp_readiness_to_server(self):
        writes = [command[2] for _, body in self.actions for command in body
                  if command[:2] == ['setprop', MTP_READY]]
        self.assertEqual(writes, ['0'])

    def test_mtp_binding_waits_for_server(self):
        for mode in ('mtp', 'mtp,adb'):
            with self.subTest(mode=mode):
                trigger, commands = self.binding_action(mode)
                self.assertIn(f'property:{MTP_READY}=1', trigger)
                self.assertIn('property:sys.usb.configfs=1', trigger)
                link = ['symlink', f'{GADGET}/functions/ffs.mtp',
                        f'{GADGET}/configs/b.1/f1']
                self.assertIn(link, commands)
                self.assertLess(commands.index(link), commands.index(
                    ['write', f'{GADGET}/UDC', '${sys.usb.controller}']))

    def test_combined_binding_requires_both_servers_in_either_order(self):
        trigger, commands = self.binding_action('mtp,adb')
        required = dict(token.removeprefix('property:').split('=', 1)
                        for token in trigger if token.startswith('property:'))
        self.assertIn(['symlink', f'{GADGET}/functions/ffs.adb',
                       f'{GADGET}/configs/b.1/f2'], commands)
        for adb, mtp in product(('0', '1'), repeat=2):
            with self.subTest(adb=adb, mtp=mtp):
                actual = {'sys.usb.config': 'mtp,adb', 'sys.usb.configfs': '1',
                          ADB_READY: adb, MTP_READY: mtp}
                matches = all(actual.get(key) == value for key, value in required.items())
                self.assertEqual(matches, adb == mtp == '1')

    def test_combined_mode_starts_adbd_without_waiting_for_mtp(self):
        self.assertTrue(any(
            'property:sys.usb.config=mtp,adb' in trigger
            and ['start', 'adbd'] in commands
            and not any(token.startswith(f'property:{MTP_READY}=') for token in trigger)
            for trigger, commands in self.actions))

    def test_none_cleans_up_both_functions(self):
        commands = [command for trigger, body in self.actions
                    if 'property:sys.usb.config=none' in trigger for command in body]
        self.assertIn(['setprop', MTP_READY, '0'], commands)
        for link in ('f1', 'f2'):
            self.assertIn(['rm', f'{GADGET}/configs/b.1/{link}'], commands)


if __name__ == '__main__':
    unittest.main()
