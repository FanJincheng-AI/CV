"""Durable local index and atomic files; execution facts belong to the Machine adapter."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import json
import os
import sqlite3
import time
from tempfile import NamedTemporaryFile

from .errors import WorkbenchError


def native_path(value):
    """Windows extended paths keep content-addressed artifact layouts usable beyond MAX_PATH."""
    path=Path(value)
    if os.name!='nt':return path
    absolute=os.path.abspath(path)
    if absolute.startswith('\\\\?\\'):return Path(absolute)
    if absolute.startswith('\\\\'):return Path('\\\\?\\UNC\\'+absolute[2:])
    return Path('\\\\?\\'+absolute)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf8")


def digest(value):
    return sha256(encoded(value)).hexdigest()


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise WorkbenchError("INVALID_JSON", f"JSON 字段重复：{key}")
            result[key] = value
        return result
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (ValueError, UnicodeError) as exc:
        raise WorkbenchError("INVALID_JSON", "需要有效的 UTF-8 JSON，数值必须有限") from exc


def atomic_bytes(path, raw):
    path = native_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        # Windows can temporarily deny replacement while another reader holds the file.
        # Retry only this local rename; never retry a device command here.
        deadline = time.monotonic() + 2
        while True:
            try:
                temporary.replace(path)
                break
            except PermissionError:
                if time.monotonic() >= deadline: raise
                time.sleep(0.02)
    finally:
        temporary.unlink(missing_ok=True)


def save(path, value):
    atomic_bytes(path, encoded(value))


def load(path):
    path=native_path(path)
    deadline=time.monotonic()+.6
    while True:
        try:return parse_json(path.read_bytes())
        except PermissionError:
            # Windows may briefly deny opening a snapshot during atomic
            # replacement. Retry this read only, never a device submission.
            if os.name!='nt' or time.monotonic()>=deadline:raise
            time.sleep(.02)


@contextmanager
def exclusive_file(path, timeout=15):
    """Cross-process task lock, automatically released if the caller exits."""
    path = native_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        deadline = time.monotonic() + timeout
        while True:
            try:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise WorkbenchError("TASK_BUSY", "同一任务正在提交；稍后查询原任务") from exc
                time.sleep(0.03)
        try:
            # Windows permits a byte lock beyond EOF. Initialize only after
            # acquiring it; a concurrent opener must not write into a held lock.
            stream.seek(0,2)
            if stream.tell()==0:
                stream.write(b"0");stream.flush()
            yield
        finally:
            stream.seek(0)
            if os.name == "nt": msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def confined(root, relative):
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        raise WorkbenchError("INVALID_ARTIFACT", "文件引用必须为任务目录内的相对路径")
    root = Path(root).resolve()
    target = (root / relative).resolve()
    if Path(relative).is_absolute() or ".." in Path(relative).parts or not target.is_relative_to(root):
        raise WorkbenchError("INVALID_ARTIFACT", "文件引用越出任务目录")
    return target


class Store:
    def __init__(self, path):
        self.path = Path(path)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, idem TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS deliveries(event_id TEXT PRIMARY KEY, state TEXT NOT NULL, body TEXT NOT NULL);
            """)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def get(self, table, key):
        if table not in {"plans", "tasks", "settings"}:
            raise ValueError(table)
        field = "key" if table == "settings" else "id"
        with self.transaction() as db:
            row = db.execute(f"SELECT body FROM {table} WHERE {field}=?", (key,)).fetchone()
        if row is None:
            raise WorkbenchError("NOT_FOUND", f"找不到 {table}：{key}")
        return json.loads(row["body"])

    def setting(self, key, default=None):
        try:
            return self.get("settings", key)
        except WorkbenchError as exc:
            if exc.code != "NOT_FOUND":
                raise
            return default

    def set_setting(self, key, value):
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, encoded(value).decode()))

    def events(self, after=0):
        with self.transaction() as db:
            rows = db.execute("SELECT seq,body FROM events WHERE seq>? ORDER BY seq LIMIT 100", (after,)).fetchall()
        return [{**json.loads(row["body"]), "local_cursor": row["seq"]} for row in rows]
