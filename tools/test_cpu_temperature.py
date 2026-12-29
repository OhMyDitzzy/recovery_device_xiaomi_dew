"""Check early thermal module loading and CPU sensor selection."""

from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RECOVERY = ROOT / 'recovery/root'
PLATFORM_MODULES = ROOT / 'prebuilt/vendor_ramdisk/lib/modules'
SCRIPT = RECOVERY / 'system/bin/init.recovery.cpu-temp.sh'
THERMAL_RC = RECOVERY / 'init.recovery.thermal.rc'


def elf_sections(data):
    offset = struct.unpack_from('<Q', data, 40)[0]
    size, count, strings = struct.unpack_from('<HHH', data, 58)
    entries = [struct.unpack_from('<IIQQQQIIQQ', data, offset + i * size)
               for i in range(count)]
    string_table = entries[strings]
    names = data[string_table[4]:string_table[4] + string_table[5]]
    return {names[e[0]:].split(b'\0', 1)[0].decode(): data[e[4]:e[4] + e[5]]
            for e in entries}


def module_symbols(sections):
    names = sections['.strtab']
    table = sections['.symtab']
    for pos in range(0, len(table), 24):
        name, info, _, index, _, _ = struct.unpack_from('<IBBHQQ', table, pos)
        yield names[name:].split(b'\0', 1)[0].decode(), info, index


def thermal_commands():
    return [tokens for line in THERMAL_RC.read_text().splitlines()
            if (tokens := shlex.split(line, comments=True))]


class CpuSensorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.link = self.root / 'cpu-temp'

    def zone(self, index, sensor, temperature=None):
        zone = self.root / f'thermal_zone{index}'
        zone.mkdir()
        (zone / 'type').write_text(sensor + '\n')
        if temperature is not None:
            (zone / 'temp').write_text(str(temperature) + '\n')
        return zone

    def select_sensor(self):
        return subprocess.run([shutil.which('sh'), str(SCRIPT), str(self.root),
                               str(self.link)], capture_output=True, text=True)

    def test_cpu_sensor_selected_by_name(self):
        self.zone(9, 'battery', 35000)
        cpu = self.zone(13, 'mtktscpu', 51200)
        self.assertEqual(self.select_sensor().returncode, 0)
        self.assertEqual(self.link.resolve(), cpu / 'temp')
        self.assertEqual(int(self.link.read_text()) // 1000, 51)

    def test_link_reads_live_temperature(self):
        cpu = self.zone(2, 'mtktscpu', 45000)
        self.assertEqual(self.select_sensor().returncode, 0)
        (cpu / 'temp').write_text('53000\n')
        self.assertEqual(self.link.read_text(), '53000\n')

    def test_missing_cpu_does_not_select_battery(self):
        self.zone(0, 'battery', 35000)
        result = self.select_sensor()
        self.assertEqual(result.returncode, 1)
        self.assertIn('mtktscpu is unavailable', result.stderr)
        self.assertFalse(self.link.is_symlink())

    def test_empty_thermal_directory(self):
        self.assertEqual(self.select_sensor().returncode, 1)
        self.assertFalse(self.link.is_symlink())

    def test_missing_temperature_file(self):
        self.zone(5, 'mtktscpu')
        self.assertEqual(self.select_sensor().returncode, 1)
        self.assertFalse(self.link.is_symlink())

    def test_existing_link_is_replaced(self):
        old = self.zone(9, 'mtktscharger', 0)
        cpu = self.zone(7, 'mtktscpu', 47000)
        self.link.symlink_to(old / 'temp')
        self.assertEqual(self.select_sensor().returncode, 0)
        self.assertEqual(self.link.resolve(), cpu / 'temp')

    def test_script_shell_syntax(self):
        subprocess.run([shutil.which('sh'), '-n', str(SCRIPT)], check=True)


class ThermalModulesTests(unittest.TestCase):
    def test_setup_runs_before_recovery_starts(self):
        self.assertIn('import /init.recovery.thermal.rc',
                      (RECOVERY / 'init.recovery.mt6768.rc').read_text())
        commands = thermal_commands()
        self.assertEqual(commands[0], ['on', 'early-fs'])
        self.assertEqual(commands[-1], ['exec', 'u:r:recovery:s0', 'root', 'root',
                         '--', '/system/bin/sh', '/system/bin/init.recovery.cpu-temp.sh'])
        self.assertEqual(commands[-2], ['insmod', '/vendor/lib/modules/thermal_monitor.ko'])
        self.assertIn('TW_CUSTOM_CPU_TEMP_PATH := "/dev/twrp-cpu-temp"',
                      (ROOT / 'BoardConfig.mk').read_text())
        self.assertIn('temp_link=${2:-/dev/twrp-cpu-temp}', SCRIPT.read_text())

    def test_modules_match_stock_ramdisk_kernel_build(self):
        stock = elf_sections((PLATFORM_MODULES / 'aee_aed.ko').read_bytes())
        version = next(value for value in stock['.modinfo'].split(b'\0')
                       if value.startswith(b'vermagic='))
        for command in thermal_commands():
            if command[0] != 'insmod':
                continue
            relative = command[1].lstrip('/')
            path = (PLATFORM_MODULES / Path(relative).name
                    if relative.startswith('lib/modules/') else RECOVERY / relative)
            with self.subTest(module=path.name):
                data = path.read_bytes()
                self.assertTrue(data.startswith(b'\x7fELF\x02\x01'))
                self.assertIn(version, elf_sections(data)['.modinfo'].split(b'\0'))

    def test_exported_module_dependencies_are_loaded_first(self):
        paths = list(PLATFORM_MODULES.glob('*.ko'))
        order = []
        for command in thermal_commands():
            if command[0] == 'insmod':
                relative = command[1].lstrip('/')
                path = (PLATFORM_MODULES / Path(relative).name
                        if relative.startswith('lib/modules/') else RECOVERY / relative)
                paths.append(path)
                order.append(path)
        symbols = {path: list(module_symbols(elf_sections(path.read_bytes())))
                   for path in set(paths)}
        exports = {name.removeprefix('__ksymtab_'): path
                   for path, table in symbols.items() for name, _, _ in table
                   if name.startswith('__ksymtab_')}
        loaded = {PLATFORM_MODULES / name for name in
                  (PLATFORM_MODULES / 'modules.load.recovery').read_text().splitlines()}
        for path in order:
            for name, info, index in symbols[path]:
                if index == 0 and info >> 4 == 1 and name in exports:
                    self.assertIn(exports[name], loaded,
                                  f'{path.name} needs {name} from {exports[name].name}')
            loaded.add(path)


if __name__ == '__main__':
    unittest.main()
