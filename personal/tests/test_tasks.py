import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from awkh_personal.tasks import TaskCatalog, MAX_OUTPUT

class TaskTests(unittest.TestCase):
    def test_fixed_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "tasks.local.json"
            path.write_text(json.dumps({
                "hello": {"argv": [sys.executable, "-c", "print('hello')"]},
                "large": {"argv": [sys.executable, "-c", "print('x'*20000)"]},
                "timeout": {"argv": [sys.executable, "-c", "import time;time.sleep(10)"], "timeout_seconds": 1},
                "env": {"argv": [sys.executable, "-c", "import os;print(os.environ.get('AWKH_TEST_SECRET','absent'))"]},
            }))
            config = TaskCatalog(str(path), root)
            self.assertEqual(config.names()["count"], 4)
            self.assertEqual(config.run("hello")["output"].strip(), "hello")
            huge = config.run("large")
            self.assertTrue(huge["output_truncated"])
            self.assertLessEqual(len(huge["output"]), MAX_OUTPUT)
            self.assertTrue(config.run("timeout")["timed_out"])
            old = os.environ.get("AWKH_TEST_SECRET")
            os.environ["AWKH_TEST_SECRET"] = "fake-test-value"
            try:
                self.assertEqual(config.run("env")["output"].strip(), "absent")
            finally:
                if old is None: os.environ.pop("AWKH_TEST_SECRET",None)
                else: os.environ["AWKH_TEST_SECRET"] = old
            with self.assertRaises(ValueError): config.run("unknown")

    def test_invalid_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); path = root / "bad.json"
            path.write_text(json.dumps({"bad": {"argv": ["python","--version"]}}))
            with self.assertRaises(ValueError): TaskCatalog(str(path), root)

if __name__ == "__main__":
    unittest.main()
