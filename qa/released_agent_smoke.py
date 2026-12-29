"""Offline smoke tests for the released Linux/macOS Agent: no enrollment."""
import hashlib
import importlib
import os
import pathlib
import tempfile
import sys
import unittest

source = pathlib.Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(source))

class ReleasedAgentSmoke(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name)
        os.environ['AWKH_AGENT_STATE'] = str(self.root / 'state')
        os.environ['AWKH_PHYSICAL_ID_FILE'] = str(self.root / 'physical-id')
        os.environ['AWKH_AGENT_BASE'] = 'http://127.0.0.1:1/v1/agent'
        self.rt = importlib.import_module('action_runtime')
        self.agent = importlib.import_module('agent')
        self.path = self.root / 'payload.txt'
        self.path.write_bytes(b'awkh-test')
        (self.root / '.hidden').write_text('test', encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_stat_list_hash(self):
        a = self.rt.execute_action
        result = a('filesystem.stat', {'path': str(self.path)})
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(result['result']['size_bytes'], 9)
        result = a('filesystem.hash.sha256', {'path': str(self.path), 'max_bytes': 9})
        self.assertEqual(result['result']['sha256'], hashlib.sha256(b'awkh-test').hexdigest())
        result = a('filesystem.list', {'path': str(self.root), 'include_hidden': False})
        self.assertEqual([x['name'] for x in result['result']['entries']], ['payload.txt'])

    def test_error_receipts(self):
        a = self.rt.execute_action
        for action, args in [('filesystem.stat', {'path':'relative'}), ('filesystem.stat', {'path':str(self.root/'missing')}), ('filesystem.hash.sha256', {'path':str(self.path), 'max_bytes':1}), ('not.a.real.action', {})]:
            with self.subTest(action=action, args=args):
                r=a(action,args)
                self.assertEqual(r['status'],'failed')
                self.assertIsNone(r['result'])
                self.assertTrue(r['error'])

    def test_fixed_command_receipts(self):
        r=self.agent.execute("printf '%s' awkh-smoke")
        self.assertEqual((r['business_status'],r['exit_code'],r['stdout']),('success',0,'awkh-smoke'))
        r=self.agent.execute('exit 7')
        self.assertEqual((r['business_status'],r['exit_code']),('failed',7))

    def test_macos_cancellation(self):
        if source.name != 'macos':
            self.skipTest('macOS-specific implementation')
        r=self.agent.execute('exit 99',cancelled=lambda:True)
        self.assertEqual((r['business_status'],r['exit_code']),('cancelled',130))
        r=self.agent.execute('sleep 2',timeout=.1)
        self.assertEqual((r['business_status'],r['exit_code']),('TASK_STALLED',124))

if __name__=='__main__':
    unittest.main(verbosity=2)
