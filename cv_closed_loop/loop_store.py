"""Small durable artifact primitives for the analysis-independent Agent loop."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .planning import _read_unique_json, json_bytes


def load(path):
    return _read_unique_json(path)


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(json_bytes(data))
        handle.flush()
        os.fsync(handle.fileno())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(data):
    return sha256(json_bytes(data)).hexdigest()


def publish(directory, write):
    directory = Path(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".loop-stage-", dir=directory.parent) as temporary:
        stage = Path(temporary) / "content"
        stage.mkdir()
        write(stage)
        try:
            stage.rename(directory)
        except OSError:
            if not directory.is_dir():
                raise


def seal(root):
    save(root / "integrity.json", {"files": {p.name: sha256(p.read_bytes()).hexdigest()
         for p in sorted(root.iterdir()) if p.is_file() and p.name != "integrity.json"}})


def verify(root):
    files = load(root / "integrity.json")["files"]
    if set(files) != {p.name for p in root.iterdir() if p.name != "integrity.json"}:
        raise ValueError("loop artifact set changed")
    for name, expected in files.items():
        path = (root / name).resolve(strict=True)
        if path.parent != root.resolve() or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("loop artifact checksum mismatch")


class LoopBusy(OSError):
    pass


@contextmanager
def lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, 2)
        if not handle.tell():
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise LoopBusy("another controller is updating this loop") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
