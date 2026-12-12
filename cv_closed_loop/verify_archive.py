"""Verify the shipped bytes before running the two offline entrypoint checks."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--python", type=Path)
    args = parser.parse_args()
    root = args.destination.resolve()
    root.mkdir(parents=True, exist_ok=False)
    with ZipFile(args.archive) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP checksum failed")
        if any(not (root / name).resolve().is_relative_to(root) for name in archive.namelist()):
            raise ValueError("ZIP path escapes destination")
        archive.extractall(root)
    manifest_path = root / "metadata/release-manifest.json"
    if not manifest_path.is_file(): manifest_path = root / "release-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    files = {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
             for p in root.rglob("*") if p.is_file() and p.name != "release-manifest.json"}
    if files != manifest["files"]:
        raise ValueError("extracted files differ from release manifest")
    result = {"archive": str(args.archive.resolve()), "sha256": sha256(args.archive.read_bytes()).hexdigest(),
              "manifest_files_verified": len(files), "zip_checksum_verified": True, "extracted_to": str(root)}
    if args.python:
        scripts_root = root / "checks" if (root / "checks").is_dir() else root
        scripts = ["verify_offline.py", "verify_automation.py"]
        if (scripts_root / "verify_baseline.py").is_file():
            scripts.append("verify_baseline.py")
        if (scripts_root / "verify_minimal_loop.py").is_file():
            scripts.append("verify_minimal_loop.py")
        if (scripts_root / "verify_model_runner.py").is_file():
            scripts.append("verify_model_runner.py")
        if (scripts_root / "verify_stop.py").is_file():
            scripts.append("verify_stop.py")
        if (scripts_root / "verify_native_stop.py").is_file():
            scripts.append("verify_native_stop.py")
        if (scripts_root / "verify_base_url.py").is_file():
            scripts.append("verify_base_url.py")
        if (scripts_root / "verify_audit.py").is_file():
            scripts.append("verify_audit.py")
        if (scripts_root / "verify_v9.py").is_file():
            scripts.append("verify_v9.py")
        if (scripts_root / "verify_local_deployment.py").is_file():
            scripts.append("verify_local_deployment.py")
        if (scripts_root / "verify_full_workflow.py").is_file():
            scripts.append("verify_full_workflow.py")
        if (scripts_root / "verify_first_plan_import.py").is_file():
            scripts.append("verify_first_plan_import.py")
        if (scripts_root / "verify_site_goal.py").is_file():
            scripts.append("verify_site_goal.py")
        for script in scripts:
            checked = subprocess.run([str(args.python.resolve()), str(scripts_root / script)],
                                     cwd=root, capture_output=True, timeout=90)
            if checked.returncode:
                raise RuntimeError(checked.stderr.decode("utf8", errors="replace"))
            result[script] = json.loads(checked.stdout)
    output = args.archive.with_suffix(".acceptance.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()
