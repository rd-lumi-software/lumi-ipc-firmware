"""Check S62 forwarding using a fake foreground detector and an isolated root."""
import os
from pathlib import Path
import subprocess
import tempfile
import shutil
import unittest

SOURCE = Path(__file__).resolve().parents[2] / 'package/lumi-t33-ai/S62lumi-ai'


class GuardAI(unittest.TestCase):
    def test_status_compares_identity_across_runtime_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ('lumi/bin', 'lumi/ai/bin', 'tmp', 'run'):
                (root / path).mkdir(parents=True)
            script = SOURCE.read_text().replace('/lumi/', './lumi/').replace(
                '/tmp/', './tmp/').replace('/run/', './run/')
            (root / 'S62').write_text(script)
            for path in ('lumi/bin/guard-manager-v1', 'run/lumi-ai.ready', 'tmp/lumi-supervisor.ready'):
                (root / path).touch()
            runtime = root / 'run/sleep'
            shutil.copy2(shutil.which('sleep'), runtime)
            installed = root / 'lumi/ai/bin/lumi-ai-detect'
            os.link(runtime, installed)
            with subprocess.Popen([runtime, '10']) as child:
                try:
                    (root / 'run/lumi-ai.pid').write_text(str(child.pid))
                    subprocess.run(['sh', 'S62', 'status'], cwd=root, check=True)
                    (root / 'run/lumi-ai.pid').write_text(str(os.getpid()))
                    self.assertNotEqual(subprocess.call(['sh', 'S62', 'status'], cwd=root), 0)
                finally:
                    child.terminate()

    def test_guard_owns_detector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ('lumi/bin', 'lumi/ai/bin', 'lumi/ai/model', 'tmp', 'run'):
                (root / path).mkdir(parents=True)
            script = SOURCE.read_text()
            script = script.replace('[ -c /dev/ingenic-npu ]', 'true').replace(
                '[ -S /tmp/lumi-core-control.sock ]', 'true')
            script = script.replace('/lumi/', './lumi/').replace('/tmp/', './tmp/').replace('/run/', './run/')
            script = script.replace('app=./lumi/ai', 'app="$PWD/lumi/ai"')
            (root / 'S62').write_text(script)
            (root / 'lumi/bin/guard-manager-v1').touch()
            (root / 'tmp/lumi-supervisor.ready').touch()
            (root / 'tmp/ai.conf').write_text(
                'LUMI_AI_ENABLED=1\nLUMI_AI_PORT=19089\nLUMI_AI_BOX_SCORE_PERCENT=48\nLUMI_AI_NICE=10\nLUMI_GUARD_REPORT_MS=1000\n')
            model = root / 'lumi/ai/model/yolov8s_640x640_t33_nv12.mgk'
            model.write_bytes(b'mock')
            (root / 'lumi/ai/model.sha256').write_bytes(subprocess.check_output(['sha256sum', model]))
            detector = root / 'lumi/ai/bin/lumi-ai-detect'
            detector.write_text('#!/bin/sh\necho "$$ $LUMI_GUARD_SOCKET $LUMI_GUARD_REPORT_MS $2 $LUMI_AI_BOX_SCORE_PERCENT $LUMI_AI_LOOPBACK_ONLY" >result\n')
            detector.chmod(0o755)
            env = dict(os.environ, LUMI_AI_VIEW_SUBNET='10.0.0.0/8', LUMI_GUARD_SOCKET='/run/lumi-guard/heartbeat.sock')
            for op in ('start', 'stop'):
                subprocess.run(['sh', 'S62', op], cwd=root, env=env, check=True)
            self.assertFalse((root / 'result').exists())
            child = subprocess.Popen(['sh', 'S62', 'guard-run'], cwd=root, env=env)
            self.assertEqual(child.wait(timeout=5), 0)
            self.assertEqual((root / 'result').read_text().strip(),
                             f'{child.pid} /run/lumi-guard/heartbeat.sock 1000 19089 48 1')

    def test_skips_cleanly_when_overlay_model_not_yet_provisioned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ('lumi/bin', 'lumi/ai/bin', 'lumi/ai/model', 'tmp', 'run'):
                (root / path).mkdir(parents=True)
            script = SOURCE.read_text()
            script = script.replace('[ -c /dev/ingenic-npu ]', 'true').replace(
                '[ -S /tmp/lumi-core-control.sock ]', 'true')
            script = script.replace('/lumi/', './lumi/').replace('/tmp/', './tmp/').replace('/run/', './run/')
            script = script.replace('app=./lumi/ai', 'app="$PWD/lumi/ai"')
            (root / 'S62').write_text(script)
            (root / 'lumi/bin/guard-manager-v1').touch()
            (root / 'tmp/lumi-supervisor.ready').touch()
            (root / 'tmp/ai.conf').write_text(
                'LUMI_AI_ENABLED=1\nLUMI_AI_PORT=19089\nLUMI_AI_BOX_SCORE_PERCENT=48\nLUMI_AI_NICE=10\nLUMI_GUARD_REPORT_MS=1000\n')
            model_path = root / 'lumi/ai/model/yolov8s_640x384_t33_nv12.mgk'
            (root / 'lumi/ai/model.sha256').write_text(f"{'0' * 64}  {model_path}\n")
            detector = root / 'lumi/ai/bin/lumi-ai-detect'
            detector.write_text('#!/bin/sh\necho unexpected >result\n')
            detector.chmod(0o755)
            env = dict(os.environ, LUMI_GUARD_SOCKET='/run/lumi-guard/heartbeat.sock')
            res = subprocess.run(['sh', 'S62', 'guard-run'], cwd=root, env=env)
            self.assertEqual(res.returncode, 0)
            self.assertFalse((root / 'result').exists())


if __name__ == '__main__':
    unittest.main()
