import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio_handshake_tools_and_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hello.txt").write_text("hello", encoding="utf-8")
            params = StdioServerParameters(command=sys.executable, args=["-m", "awkh_personal", "--root", str(root)])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=15)
                    listing = await asyncio.wait_for(session.list_tools(), timeout=15)
                    self.assertEqual({t.name for t in listing.tools}, {"system_info", "disk_usage", "filesystem_stat", "filesystem_list", "filesystem_hash", "process_list"})
                    result = await asyncio.wait_for(session.call_tool("filesystem_hash", {"relative_path": "hello.txt"}), timeout=15)
                    self.assertFalse(result.isError)
                    self.assertIn(hashlib.sha256(b"hello").hexdigest(), str(result))
                    bad = await asyncio.wait_for(session.call_tool("filesystem_stat", {"relative_path": "../outside"}), timeout=15)
                    self.assertIn("failed", str(bad))

    async def test_opt_in_tasks_over_stdio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"; root.mkdir()
            config = Path(tmp) / "tasks.local.json"
            config.write_text(json.dumps({"good": {"argv": [sys.executable, "-c", "print('hello')"]}, "bad": {"argv": [sys.executable, "-c", "raise SystemExit(3)"]}}))
            params = StdioServerParameters(command=sys.executable, args=["-m", "awkh_personal", "--root", str(root), "--tasks", str(config)])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=15)
                    listing = await session.list_tools()
                    self.assertIn("run_local_task", [t.name for t in listing.tools])
                    r = await session.call_tool("run_local_task", {"name": "good"})
                    self.assertIn("hello", str(r))
                    r = await session.call_tool("run_local_task", {"name": "bad"})
                    self.assertIn("TaskFailed", str(r))
                    missing = await session.call_tool("run_local_task", {"name": "unknown"})
                    self.assertIn("failed", str(missing))

if __name__ == "__main__":
    unittest.main()
