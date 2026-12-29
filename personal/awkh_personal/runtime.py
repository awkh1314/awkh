"""Local action runtime. Adapted from AWKH device action/receipt primitives.

No cloud identity, registration, polling, network transport, or hosted configuration.
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import time
from pathlib import Path
from typing import Any, Callable

import psutil

RUNTIME_VERSION = "0.1.0-preview"
HASH_LIMIT = 64 * 1024 * 1024


def receipt(action: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    started = time.monotonic()
    try:
        return {
            "status": "succeeded", "result": fn(), "error": None,
            "observation": {"action_type": action, "runtime_version": RUNTIME_VERSION,
                            "duration_ms": round((time.monotonic() - started) * 1000, 3)},
        }
    except (OSError, ValueError, TypeError) as exc:
        # Avoid printing stack traces, absolute paths, credentials, or environment data.
        return {
            "status": "failed", "result": None, "error": {"kind": type(exc).__name__,
                        "message": "Action rejected or unavailable."},
            "observation": {"action_type": action, "runtime_version": RUNTIME_VERSION,
                            "duration_ms": round((time.monotonic() - started) * 1000, 3)},
        }


def _limit(value: int, upper: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= upper:
        raise ValueError("invalid limit")
    return value


def _excluded(name: str) -> bool:
    lower = name.lower()
    return (lower.startswith(".") or lower in {"credentials", "secrets", "keys"}
            or lower.endswith((".pem", ".key", ".p12", ".pfx", ".kdbx"))
            or lower in {"id_rsa", "id_ed25519", "credentials.json", "secrets.json"})


def _is_link(path: Path) -> bool:
    st = path.lstat()
    return (stat.S_ISLNK(st.st_mode)
            or bool(getattr(st, "st_file_attributes", 0) &
                    getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


class LocalRuntime:
    def __init__(self, root: str | Path) -> None:
        root = Path(root).expanduser().absolute()
        if not root.is_dir() or _is_link(root):
            raise ValueError("root must be an existing ordinary directory")
        self.root = root.resolve(strict=True)
        if self.root == Path(self.root.anchor) or self.root == Path.home().resolve():
            raise ValueError("choose a dedicated workspace, not the drive root or home")

    def _path(self, rel: str) -> Path:
        if not isinstance(rel, str) or "\x00" in rel or len(rel) > 2048:
            raise ValueError("invalid path")
        # On all hosts reject Windows drive/UNC/ADS and backslash syntax.
        if "\\" in rel or ":" in rel or rel.startswith("/"):
            raise ValueError("use relative forward-slash paths")
        if rel in ("", "."):
            return self.root
        parts = rel.split("/")
        if any(not part or part in (".", "..") or _excluded(part) for part in parts):
            raise ValueError("path component rejected")
        cur = self.root
        for part in parts:
            cur = cur / part
            if _is_link(cur):
                raise ValueError("links and reparse points are not supported")
        resolved = cur.resolve(strict=True)
        if not resolved.is_relative_to(self.root):
            raise ValueError("path outside root")
        return resolved

    def _relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def info(self) -> dict[str, Any]:
        mem = psutil.virtual_memory()
        return {"os": platform.system(), "os_release": platform.release(),
                "architecture": platform.machine(), "python": platform.python_version(),
                "logical_cpus": psutil.cpu_count(), "memory_total_bytes": mem.total,
                "memory_available_bytes": mem.available,
                "mode": "local-stdio", "version": RUNTIME_VERSION}

    def disk(self) -> dict[str, Any]:
        d = shutil.disk_usage(self.root)
        return {"total_bytes": d.total, "used_bytes": d.used, "free_bytes": d.free}

    def file_stat(self, relative_path: str) -> dict[str, Any]:
        p = self._path(relative_path)
        s = p.lstat()
        kind = "directory" if stat.S_ISDIR(s.st_mode) else "file" if stat.S_ISREG(s.st_mode) else "other"
        return {"relative_path": self._relative(p), "type": kind,
                "size_bytes": s.st_size, "modified_unix": s.st_mtime}

    def file_list(self, relative_path: str = ".", limit: int = 100) -> dict[str, Any]:
        p = self._path(relative_path)
        limit = _limit(limit, 500)
        rows: list[dict] = []
        truncated = False
        # Bounded enumeration; order is the underlying directory's order.
        with os.scandir(p) as entries:
            for entry in entries:
                if _excluded(entry.name):
                    continue
                try:
                    child = p / entry.name
                    if _is_link(child):
                        continue
                    s = child.lstat()
                    if not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)):
                        continue
                    if len(rows) >= limit:
                        truncated = True
                        break
                    rows.append({"name": entry.name, "type": "directory" if stat.S_ISDIR(s.st_mode) else "file",
                                 "size_bytes": s.st_size, "modified_unix": s.st_mtime})
                except OSError:
                    continue
        return {"relative_path": self._relative(p), "entries": rows, "count": len(rows), "truncated": truncated}

    def file_hash(self, relative_path: str, max_bytes: int = HASH_LIMIT) -> dict[str, Any]:
        limit = _limit(max_bytes, HASH_LIMIT)
        p = self._path(relative_path)
        before = p.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError("not a bounded regular file")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        h = hashlib.sha256()
        n = 0
        fd = os.open(p, flags)
        with os.fdopen(fd, "rb") as file:
            opened = os.fstat(file.fileno())
            if (not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened)
                    or opened.st_size > limit):
                raise ValueError("file changed or exceeds bound")
            while block := file.read(min(1024 * 1024, limit - n + 1)):
                n += len(block)
                if n > limit:
                    raise ValueError("file grew past bound")
                h.update(block)
            end = os.fstat(file.fileno())
            if (opened.st_mtime_ns, opened.st_size) != (end.st_mtime_ns, end.st_size):
                raise ValueError("file modified during hashing")
        return {"relative_path": self._relative(p), "sha256": h.hexdigest(), "bytes_hashed": n}

    def processes(self, limit: int = 30) -> dict[str, Any]:
        limit = _limit(limit, 100)
        rows = []
        # Do not expose command-line options, environment, usernames or working directories.
        for proc in psutil.process_iter(["pid", "name", "status", "memory_info"]):
            try:
                i = proc.info
                mem = i.get("memory_info")
                rows.append({"pid": i["pid"], "name": i["name"], "status": i["status"],
                             "rss_bytes": mem.rss if mem else None})
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        rows.sort(key=lambda r: (-(r["rss_bytes"] or 0), r["pid"]))
        return {"processes": rows[:limit], "count": min(limit, len(rows)), "truncated": len(rows) > limit}
