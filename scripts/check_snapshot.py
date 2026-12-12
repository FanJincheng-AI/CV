"""Verify the initial imported source bytes and the unchanged release archive."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def check():
    snapshot = json.loads((ROOT / 'SOURCE_SNAPSHOT.json').read_text('utf-8'))
    changed = []
    for name, entry in snapshot['files'].items():
        path = ROOT / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != entry['imported_sha256']:
            changed.append(name)
    archive = ROOT / snapshot['baseline_package']['path']
    if sha256(archive.read_bytes()).hexdigest() != snapshot['baseline_package']['sha256']:
        changed.append('baseline-package-bytes')
    with zipfile.ZipFile(archive) as stream:
        manifest = json.loads(stream.read('CV_Machine/package-manifest.json'))
        for name, digest in manifest['files'].items():
            if sha256(stream.read('CV_Machine/' + name)).hexdigest() != digest:
                changed.append('archive:' + name)
    result = {'ok': not changed, 'files_checked': len(snapshot['files']),
              'package_entries_checked': len(manifest['files']), 'differences': changed}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(check())
