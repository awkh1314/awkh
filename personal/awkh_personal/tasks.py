"""Optional owner-defined, fixed local tasks. No model-provided argv or shell strings."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
from typing import Any

MAX_OUTPUT = 16 * 1024
NAME = re.compile(r"[a-zA-Z0-9_-]{1,48}\Z")


class TaskCatalog:
    def __init__(self, path: str, root: Path) -> None:
        self.root = root
        p = Path(path).expanduser()
        if p.stat().st_size > 65536:
            raise ValueError("task file too large")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not 1 <= len(data) <= 32:
            raise ValueError("task file requires 1 to 32 entries")
        self.tasks: dict[str, tuple[list[str], int]] = {}
        for name, spec in data.items():
            if not isinstance(name, str) or not NAME.fullmatch(name) or not isinstance(spec, dict):
                raise ValueError("invalid task")
            if set(spec) - {"argv", "timeout_seconds"}:
                raise ValueError("unsupported task field")
            args = spec.get("argv")
            timeout = spec.get("timeout_seconds", 10)
            if (not isinstance(args, list) or not 1 <= len(args) <= 32 or
                    any(not isinstance(a, str) or not a or "\x00" in a or len(a) > 2048 for a in args) or
                    isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 60):
                raise ValueError("invalid argv or timeout")
            exe = Path(args[0])
            if not exe.is_absolute() or not exe.is_file():
                raise ValueError("argv[0] must be an existing absolute executable path")
            if os.name == "nt" and exe.suffix.lower() != ".exe":
                raise ValueError("Windows task executables must be .exe files")
            self.tasks[name] = (list(args), timeout)

    def names(self) -> dict[str, Any]:
        return {"tasks": sorted(self.tasks), "count": len(self.tasks)}

    def run(self, name: str) -> dict[str, Any]:
        if name not in self.tasks:
            raise ValueError("unknown task")
        argv, timeout = self.tasks[name]
        # A fixed owner-configured command still runs with the owner's OS permissions.
        # Do not pass the agent's API keys or environment through to the child.
        keep = {"PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL"}
        env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        # stdout + stderr share one bounded buffer; no interactive stdin.
        data = bytearray()
        truncated = False
        proc = subprocess.Popen(argv, cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, shell=False, env=env,
                                start_new_session=os.name != "nt")
        assert proc.stdout is not None
        def drain() -> None:
            nonlocal truncated
            try:
                while block := proc.stdout.read(4096):
                    room = MAX_OUTPUT - len(data)
                    data.extend(block[:max(room, 0)])
                    if len(block) > room:
                        truncated = True
            except (OSError, ValueError):
                pass
        worker = threading.Thread(target=drain, daemon=True)
        worker.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            # The catalog supports short foreground commands, not detached services.
            # POSIX process group cleanup also prevents a same-group child holding the pipe open.
            if timed_out:
                if os.name != "nt":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                elif proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)
        worker.join(timeout=2)
        if worker.is_alive():
            # Windows descendants may keep the pipe open. Avoid blocking the MCP session.
            truncated = True
        else:
            proc.stdout.close()
        return {"task": name, "outcome": "succeeded" if proc.returncode == 0 and not timed_out else "failed",
                "exit_code": proc.returncode, "timed_out": timed_out,
                "output": data.decode("utf-8", errors="replace"), "output_truncated": truncated}
