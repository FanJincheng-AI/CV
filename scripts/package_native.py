"""Create a development package from local builds, without changing the baseline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'releases/cv-machine-v16-20261209-r12-3-unified-entry/CV_Machine.zip'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', required=True, help='A distinct name for this development build')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/CV_Machine.zip')
    args = parser.parse_args()
    if args.release == 'cv-machine-v16-20261209-r12-3-unified-entry':
        parser.error('Development builds must use a different release name')
    output = args.output.resolve()
    if output == BASE.resolve():
        parser.error('The baseline package cannot be overwritten')
    native = ROOT / 'cv_machine/native'
    built = ROOT / 'artifacts/native'
    replacements = {
        'bin/CVEntry.exe': built / 'CVEntry.exe',
        'application-overlay/自动化CV测试平台_Remote.exe': built / '自动化CV测试平台_Remote.exe',
        'application-overlay/自动化CV测试平台_Remote.exe.config': built / '自动化CV测试平台_Remote.exe.config',
    }
    for path in replacements.values():
        if not path.is_file():
            parser.error(f'Missing build output: {path}; run scripts/Build-Native.ps1 first')
    with zipfile.ZipFile(BASE) as archive:
        payload = {name.removeprefix('CV_Machine/'): archive.read(name)
                   for name in archive.namelist() if not name.endswith('/')}
    for name in list(payload):
        if name.startswith('source/') and (native / name.removeprefix('source/')).is_file():
            replacements[name] = native / name.removeprefix('source/')
        if name.startswith('scripts/') and (ROOT / 'cv_machine/b-side' / name).is_file():
            replacements[name] = ROOT / 'cv_machine/b-side' / name
    replacements['Start-CV.cmd'] = ROOT / 'cv_machine/b-side/Start-CV.cmd'
    replacements['config/machine.json'] = ROOT / 'cv_machine/b-side/config/machine.json'
    for name, path in replacements.items():
        payload[name] = path.read_bytes()
    manifest = json.loads(payload.pop('package-manifest.json'))
    manifest['release'] = args.release
    manifest['files'] = {name: sha256(data).hexdigest() for name, data in sorted(payload.items())}
    payload['package-manifest.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payload.items()):
            archive.writestr('CV_Machine/' + name, data)
    print(json.dumps({'package': str(output), 'release': args.release,
                      'sha256': sha256(output.read_bytes()).hexdigest(), 'deployed': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
