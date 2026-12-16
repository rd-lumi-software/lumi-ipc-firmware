"""Exercise S61 budget logic in a temporary directory with stubbed device operations."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'board/t33gs-prj008/overlay/etc/init.d/S61lumi-streamer-watch'


class GuardRecovery(unittest.TestCase):
    def run_case(self, budget, previous='', inhibit='', overlay=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if previous:
                (root / 'recovery').write_text(previous + '\n')
            if inhibit:
                (root / inhibit).touch()
            cmd = """
. "$1"
REQUESTED=./requested
INHIBIT=./stopped
OTA_LOCK=./upgrade
RECOVERY=./recovery
LUMI_GUARD_MAX_REBOOTS=$2
mounted=$3
managed() { return 0; }
mountpoint() { test "$mounted" = True; }
streamer_running() { return 1; }
logger() { :; }
reboot() { echo requested >>calls; }
recover
recover
"""
            subprocess.run(['sh', '-c', cmd, 'test', str(SCRIPT), str(budget), str(overlay)],
                           cwd=root, check=True)
            return (root / 'calls').read_text() if (root / 'calls').exists() else ''

    def test_single_request_with_budget(self):
        self.assertEqual(self.run_case(1), 'requested\n')
        self.assertEqual(self.run_case(1, '1 different core'), '')
        self.assertEqual(self.run_case(2, '1 different core'), 'requested\n')

    def test_safe_mode(self):
        self.assertEqual(self.run_case(0), '')
        self.assertEqual(self.run_case(2, 'broken'), '')
        self.assertEqual(self.run_case(2, overlay=False), '')
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        self.assertEqual(self.run_case(2, f'1 {boot} previous'), '')

    def test_maintenance(self):
        for marker in ('upgrade', 'stopped'):
            self.assertEqual(self.run_case(2, inhibit=marker), '')


if __name__ == '__main__':
    unittest.main()
