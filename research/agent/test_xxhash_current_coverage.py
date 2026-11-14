import json
from pathlib import Path
import unittest
HERE=Path(__file__).resolve().parent
class PoolTest(unittest.TestCase):
    def test_pool_and_roles(self):
        x=json.loads((HERE/'xxhash-current-coverage/outcome.json').read_text());inventory=json.loads((HERE/'xxhash-application/inventory.json').read_text())
        self.assertEqual([r['formula'] for r in x['rows']],[r['formula'] for r in inventory['pool']]);self.assertEqual(len(x['rows']),41)
        self.assertEqual(sum(r['role']=='training' for r in x['rows']),16);self.assertEqual(sum(r['role']=='consumed_evaluation' for r in x['rows']),16)
        self.assertEqual(sum(r['label'] is None for r in x['rows']),9)
    def test_reference_evaluation_replay(self):
        x=json.loads((HERE/'xxhash-current-coverage/outcome.json').read_text());prior=json.loads((HERE/'residual-resolution/outcome.json').read_text())['results']['xxhash-coverage-expansion']['overall']['candidate']['metrics']
        self.assertEqual(x['errors_by_role']['consumed_evaluation']['metrics'],prior)
