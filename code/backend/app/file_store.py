"""Atomic filesystem persistence and one-way import of the previous version."""
import json
import os
from pathlib import Path
from uuid import UUID, uuid4


def atomic_bytes(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        atomic_at(directory, path.name, content)
    finally:
        os.close(directory)


def atomic_at(directory, name, content):
    temp = ".lcr-" + uuid4().hex
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(temp, flags, 0o600, dir_fd=directory), "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        try:
            os.unlink(temp, dir_fd=directory)
        except FileNotFoundError:
            pass


def write_json(path, value):
    atomic_bytes(path, json.dumps(value, ensure_ascii=False).encode("utf-8"))


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def entry(root, category, identifier):
    return root / category / (str(UUID(str(identifier))) + ".json")


def previous_version(root):
    legacy = root / "history.sqlite3"
    if not legacy.is_file() or (root / ".legacy-imported").exists():
        return
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as source:
        tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("research", "projects", "questions"):
            if table not in tables:
                continue
            for row in source.execute(f"SELECT * FROM {table}"):
                path = entry(root, table, row[0])
                if path.exists():
                    continue
                if table == "research":
                    data = json.loads(row[1])
                else:
                    data = {"id": row[0], "name": row[-1]}
                    if table == "questions":
                        data["project_id"] = row[1]
                write_json(path, data)
    atomic_bytes(root / ".legacy-imported", b"1\n")


def entries(root, category):
    return [read_json(path) for path in sorted((root / category).glob("*.json"))]
