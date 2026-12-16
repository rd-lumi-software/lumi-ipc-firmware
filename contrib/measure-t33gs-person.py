#!/usr/bin/env python3
"""Measure a temporary PRJ008 rootfs. Never emit an OTA or flashable image."""
import argparse
import hashlib
import json
import lzma
import io
import tarfile
from pathlib import Path
import shutil
import subprocess
import tempfile

LUMI = Path(__file__).resolve().parents[1] / 'lumi'
BOARD = LUMI / 'board/t33gs-prj008'
PACKAGE = LUMI / 'package/lumi-t33-ai'
CORE = 'ipc-stream-core'


def run(*args):
    subprocess.run(args, check=True)


def prune_unused(root):
    """Keep the SDK's libgcc. Refuse to prune on any ambiguous loader."""
    system = root / 'lib/libgcc_s.so.1'
    sdk = root / 'lumi/lib'
    if not (sdk / 'libgcc_s.so.1').is_file():
        raise ValueError('Missing SDK libgcc')
    for path in root.rglob('*'):
        if path.is_symlink() or not path.is_file() or path == system:
            continue
        data = path.read_bytes()
        if b'libgcc_s.so.1' not in data or path == root / 'lumi/manifest.json':
            continue
        if path.parent == sdk:
            continue
        if path in (root / 'lumi/bin/ipc-stream-core', root / 'lumi/bin/lumi-guard') and b'/opt/ingenic-t33/lib' in data:
            continue
        if path == root / 'lumi/ai/bin/lumi-ai-detect' and b':/lumi/lib' in (
                root / 'etc/init.d/S62lumi-ai').read_bytes():
            continue
        raise ValueError(f'Check libgcc dependency before pruning: {path}')
    system.unlink(missing_ok=True)


def describe_trial(lumi, digest):
    # Include the changed file inventory in the estimate. Keep the trial
    # separate from the signed-off gateway build receipt.
    profile = lumi / 'gateway-profile.json'
    previous = json.loads(profile.read_text())
    previous.update(sha256=digest, trial_only=True)
    profile.write_text(json.dumps(previous, indent=2) + '\n')
    manifest = lumi / 'manifest.json'
    base = json.loads(manifest.read_text())
    files, links = {}, {}
    for path in sorted(lumi.rglob('*')):
        name = str(path.relative_to(lumi))
        if path.is_symlink():
            links[name] = str(path.readlink())
        elif path.is_file() and path != manifest:
            files[name] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                               mode=oct(path.stat().st_mode & 0o777))
    trial = dict(version=1, model=base['model'], files=files, symlinks=links,
                 base_sources=base['sources'], trial_only=True)
    manifest.write_text(json.dumps(trial, indent=2) + '\n')


def pack_runtime(root, dest):
    """Share a compression dictionary. Each verified ELF keeps its own process."""
    paths = (dest / CORE, root / 'lumi/ai/bin/lumi-ai-detect', dest / 'relay-agent.t33gs')
    expected = {p.name: p.read_bytes() for p in paths}
    hashes = ''.join(hashlib.sha256(data).hexdigest() + '  ' + name + '\n'
                     for name, data in expected.items())
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for name, data in expected.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    (dest / 'runtime.tar.xz').write_bytes(lzma.compress(
        buf.getvalue(), check=lzma.CHECK_CRC32, filters=[{
            'id': lzma.FILTER_LZMA2, 'preset': 9 | lzma.PRESET_EXTREME,
            'dict_size': 16 << 20, 'lc': 2, 'lp': 2, 'pb': 2,
        }]))
    (dest / 'runtime.sha256').write_text(hashes)
    for path in paths:
        path.write_bytes(b'')
        path.chmod(0o644)
    shutil.copy2(PACKAGE / 'S34lumi-guard-runtime', root / 'etc/init.d')
    return expected


def measure(args, tmp):
    root = tmp / 'root'
    tools = args.userspace / 'host/bin'
    run(tools / 'unsquashfs', '-no-progress', '-processors', '2', '-d', root,
        args.userspace / 'images/rootfs.squashfs')
    run('python3', LUMI / 'scripts/verify-t33-lumi-image.py', root)
    dest = root / 'lumi/bin'
    init = root / 'etc/init.d'
    for name in ('ipc-stream-services', 'ipc-stream-recorder', 'ipc-voice-worker'):
        (dest / name).unlink()
    if not (dest / 'lumi-config').is_symlink() or (dest / 'lumi-config').readlink() != Path(CORE):
        raise ValueError('Expected lumi-config to link to ipc-stream-core')
    binary = args.core.read_bytes()
    if b'--check-voice-config' not in binary or b'/dev/lumi-riscv-mem' not in binary:
        raise ValueError('Expected embedded Voice with the RISC-V backend')
    if 'FP ABI: Hard float' not in subprocess.check_output(['readelf', '-A', args.core], text=True):
        raise ValueError('Expected hard-float core')
    shutil.copy2(args.supervisor, dest / 'ipc-stream-supervisor')
    shutil.copy2(args.supervisor.with_name('lumi-gateway-permissions'), dest)
    shutil.copy2(BOARD / 'overlay/lumi/camera-profile.json', root / 'lumi')
    shutil.copy2(BOARD / 'overlay/etc/init.d/S60lumi-streamer', init)
    (dest / 'embedded-workers-v1').write_text('t33gs-embedded-voice\n')
    if args.relay:
        info = subprocess.check_output(['readelf', '-Al', args.relay], text=True)
        if 'FP ABI: Soft float' not in info or 'Requesting program interpreter' in info:
            raise ValueError('Expected a static soft-float relay')
        shutil.copy2(args.relay, dest / 'relay-agent.t33gs')
    run('bash', PACKAGE / 'install.sh', args.bundle, root)
    digest = hashlib.sha256(binary).hexdigest()
    shutil.copy2(args.core, dest / CORE)
    if args.guard:
        run('bash', LUMI / 'scripts/install-guard-trial.sh', root,
            args.supervisor.resolve().parents[2], args.guard)
    if args.prune:
        prune_unused(root)
    combined = str(args.guard) == 'multicall' and not args.raw
    if combined:
        expected = pack_runtime(root, dest)
    elif not args.raw:
        shutil.copy2(PACKAGE / 'S34lumi-core', init)
        (dest / CORE).write_bytes(b'')
        (dest / CORE).chmod(0o644)
        (dest / (CORE + '.sha256')).write_text(digest + '  ' + CORE + '\n')
        packed = dest / (CORE + '.xz')
        packed.write_bytes(lzma.compress(binary, check=lzma.CHECK_CRC32, filters=[{
            'id': lzma.FILTER_LZMA2, 'preset': 9 | lzma.PRESET_EXTREME,
            'dict_size': 16 << 20, 'lc': 2, 'lp': 2, 'pb': 2,
        }]))
    for name in ('S34lumi-core', 'S34lumi-guard-runtime', 'S60lumi-streamer', 'S62lumi-ai'):
        if (init / name).exists():
            run('sh', '-n', init / name)
    describe_trial(root / 'lumi', digest)
    image = tmp / 'estimate.sqfs'
    run(tools / 'mksquashfs', root, image, '-comp', 'xz', '-b', '1M',
        '-all-root', '-processors', '3', '-no-progress', '-quiet')
    extract = tools / 'unsquashfs'
    def read(path):
        return subprocess.check_output([extract, '-cat', image, path])

    if combined:
        core = read('lumi/bin/runtime.tar.xz')
        unpacked = tmp / 'unpacked'
        unpacked.mkdir()
        restored = subprocess.check_output(['busybox', 'xzcat'], input=core)
        subprocess.run(['busybox', 'tar', '-xf', '-', *expected], input=restored,
                       cwd=unpacked, check=True)
        subprocess.run(['busybox', 'sha256sum', '-c', '-'], cwd=unpacked,
                       input=read('lumi/bin/runtime.sha256'), check=True)
        for name, data in expected.items():
            if (unpacked / name).read_bytes() != data:
                raise ValueError(f'Runtime round trip failed for {name}')
    else:
        core = read('lumi/bin/' + CORE + ('' if args.raw else '.xz'))
        if (core if args.raw else lzma.decompress(core)) != binary:
            raise ValueError('Core round trip failed')
        if not args.raw:
            restored = subprocess.check_output(['busybox', 'xzcat'], input=core)
            if restored != binary:
                raise ValueError('BusyBox round trip failed')
    if str(args.guard) == 'multicall':
        if (dest / 'lumi-guard').readlink() != Path(CORE):
            raise ValueError('Guard link missing')
    elif args.guard and read('lumi/bin/lumi-guard') != args.guard.read_bytes():
        raise ValueError('Guard round trip failed')
    model, = (root / 'lumi/ai/model').glob('*.mgk')
    if read(str(model.relative_to(root))) != model.read_bytes():
        raise ValueError('Model round trip failed')
    layout = json.loads((BOARD / 'layout.json').read_text())
    limit = next(p['bytes'] for p in layout['partitions'] if p['name'] == 'root')
    size = image.stat().st_size
    print(json.dumps(dict(core_sha256=digest, core_bytes=len(binary), packed_bytes=len(core), combined=combined,
                          rootfs_bytes=size, limit_bytes=limit, free_bytes=limit-size)))
    return int(size > limit)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('userspace', 'core', 'supervisor', 'bundle'):
        parser.add_argument('--' + arg, type=Path, required=True)
    parser.add_argument('--guard', type=Path, help='Phase 3 ELF path or multicall')
    parser.add_argument('--relay', type=Path)
    parser.add_argument('--prune', action='store_true', help='Omit unreferenced system libgcc')
    parser.add_argument('--raw', action='store_true', help='Measure uncompressed ELF storage')
    with tempfile.TemporaryDirectory() as work:
        raise SystemExit(measure(parser.parse_args(), Path(work)))
