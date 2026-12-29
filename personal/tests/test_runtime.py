import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from awkh_personal.runtime import LocalRuntime, receipt


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspace"
        self.root.mkdir()
        (self.root / "sample.txt").write_text("hello", encoding="utf-8")
        (self.root / ".env").write_text("this-is-a-test", encoding="utf-8")
        (self.root / "secrets.json").write_text("{}", encoding="utf-8")
        self.local = LocalRuntime(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_system_and_disk(self):
        self.assertEqual(self.local.info()["mode"], "local-stdio")
        self.assertGreater(self.local.disk()["total_bytes"], 0)

    def test_stat(self):
        self.assertEqual(self.local.file_stat("sample.txt")["size_bytes"], 5)

    def test_list_hides_sensitive(self):
        self.assertEqual([r["name"] for r in self.local.file_list()["entries"]], ["sample.txt"])

    def test_hash(self):
        self.assertEqual(self.local.file_hash("sample.txt")["sha256"], hashlib.sha256(b"hello").hexdigest())

    def test_absolute_and_traversal_and_secret_paths(self):
        for path in ("../outside", "/etc/passwd", "C:/Windows", "a/../sample.txt", ".env", "secrets.json", "a\\b", "a:b"):
            with self.subTest(path=path):
                with self.assertRaises((ValueError, OSError)):
                    self.local.file_stat(path)

    def test_symlink(self):
        outside = Path(self.temp.name) / "outside.txt"
        outside.write_text("outside")
        try:
            (self.root / "link.txt").symlink_to(outside)
        except OSError:
            self.skipTest("symlink unavailable on this machine")
        with self.assertRaises(ValueError):
            self.local.file_hash("link.txt")
        self.assertNotIn("link.txt", [r["name"] for r in self.local.file_list()["entries"]])

    def test_hash_and_list_bounds(self):
        with self.assertRaises(ValueError):
            self.local.file_hash("sample.txt", 4)
        with self.assertRaises(ValueError):
            self.local.file_list(limit=501)
        with self.assertRaises(ValueError):
            self.local.processes(101)
        (self.root / "more.txt").write_text("more")
        self.assertTrue(self.local.file_list(limit=1)["truncated"])

    def test_receipt(self):
        ok = receipt("filesystem.stat", lambda: self.local.file_stat("sample.txt"))
        bad = receipt("filesystem.stat", lambda: self.local.file_stat("../bad"))
        self.assertEqual(ok["status"], "succeeded")
        self.assertEqual(bad["status"], "failed")
        self.assertIsNone(bad["result"])
        self.assertNotIn("../bad", repr(bad))

    def test_process_privacy(self):
        data = self.local.processes(3)
        self.assertLessEqual(data["count"], 3)
        for proc in data["processes"]:
            self.assertEqual(set(proc), {"pid", "name", "status", "rss_bytes"})

    def test_root_reject(self):
        with self.assertRaises(ValueError):
            LocalRuntime(Path.home())
        with self.assertRaises(ValueError):
            LocalRuntime(Path(self.root.anchor))

if __name__ == "__main__":
    unittest.main()
