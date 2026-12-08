"""Negative tests: reviewed profile and file identity guards. No simulator."""
import copy, tempfile, json, unittest
from pathlib import Path
from verify_baseline import HERE,check_profile,verified_bytes
from directed_adapter import Blocked,sha
class Guards(unittest.TestCase):
    def setUp(self):
        self.b=json.loads((HERE/'BASELINE.json').read_text());self.p=json.loads((HERE/'profiles/nominal__A.json').read_text())
    def check(self,p):return check_profile(p,self.b,'nominal','A')
    def test_valid(self):self.assertEqual(self.check(self.p)['activation'],'BLOCKED_REVIEW_ONLY')
    def test_runtime_rejected(self):
        p=copy.deepcopy(self.p);p['runtime_enabled']=True
        with self.assertRaises(Blocked):self.check(p)
    def test_simulation_rejected(self):
        p=copy.deepcopy(self.p);p['simulation_authorised']=True
        with self.assertRaises(Blocked):self.check(p)
    def test_roles_rejected(self):
        p=copy.deepcopy(self.p);p['role_ids'].reverse()
        with self.assertRaises(Blocked):self.check(p)
    def test_unapproved_change_rejected(self):
        p=copy.deepcopy(self.p);p['remapping_approved']=True
        with self.assertRaises(Blocked):self.check(p)
    def test_legacy_routing_rejected(self):
        p=copy.deepcopy(self.p);p['routing_mode']='legacy_undirected'
        with self.assertRaises(Blocked):self.check(p)
    def test_changed_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); f=root/'input.csv';f.write_bytes(b'changed')
            with self.assertRaises(Blocked):verified_bytes(root,{'path':'input.csv','sha256':sha(b'original')})
    def test_parent_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Blocked):verified_bytes(Path(tmp),{'path':'../outside','sha256':'0'*64})
if __name__=='__main__':unittest.main(verbosity=2)
