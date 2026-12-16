"""Exercise the real S34 unpack and verification commands with mock bind mounts."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('sizing', REPO / 'contrib/measure-t33gs-person.py')
SIZING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SIZING)


class GuardStage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'lumi/bin'
        self.init = self.root / 'etc/init.d'
        for path in (self.bin, self.init, self.root / 'lumi/ai/bin', self.root / 'run'):
            path.mkdir(parents=True)
        for name in ('guard-manager-v1', 'embedded-workers-v1'):
            (self.bin / name).touch()
        for name in ('ipc-stream-core', 'relay-agent.t33gs', '../ai/bin/lumi-ai-detect'):
            (self.bin / name).write_bytes(name.encode() * 100)
        self.expected = SIZING.pack_runtime(self.root, self.bin)
        script = (self.init / 'S34lumi-guard-runtime').read_text()
        self.script = script.replace('bin=/lumi/bin', 'bin=$PWD/lumi/bin').replace(
            'ram=/run/lumi-embedded', 'ram=$PWD/run/lumi-embedded').replace(
            "grep -q ' /run tmpfs ' /proc/mounts",
            'mount() { echo "$3" >> "$ram/binds"; }')

    def stage(self):
        return subprocess.run(['busybox', 'sh', '-c', self.script, 'S34', 'start'],
                              cwd=self.root, capture_output=True, timeout=10)

    def test_core_published_last(self):
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        ram = self.root / 'run/lumi-embedded'
        self.assertEqual((ram / 'binds').read_text().splitlines()[-1],
                         str(self.bin / 'ipc-stream-core'))
        for name, data in self.expected.items():
            self.assertEqual((ram / name).read_bytes(), data)
        self.assertNotEqual(self.stage().returncode, 0)

    def test_digest_mismatch_prevents_all_mounts(self):
        checks = self.bin / 'runtime.sha256'
        checks.write_text('0' * 64 + checks.read_text()[64:])
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse((self.root / 'run/lumi-embedded/binds').exists())

    def test_truncation_prevents_all_mounts(self):
        packed = self.bin / 'runtime.tar.xz'
        packed.write_bytes(packed.read_bytes()[:32])
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse((self.root / 'run/lumi-embedded/binds').exists())


if __name__ == '__main__':
    unittest.main()
