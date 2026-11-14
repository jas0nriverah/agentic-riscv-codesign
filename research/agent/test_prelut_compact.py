import copy
import unittest
from prelut_compact_features import features,COLUMNS
from prelut_compact_comparison import fold_ids
from test_prelut_graph_features import fixture

class CompactFeatures(unittest.TestCase):
    def test_output_reuse_and_constant_statistics(self):
        a=fixture();b=copy.deepcopy(a);b['ports']['result']['bits']=[3,3,'1']
        x=dict(zip(COLUMNS,features(b)))
        self.assertEqual(x['repeated_output_bits'],1)
        self.assertEqual(x['constant_outputs'],1)
        self.assertEqual(x['constant_input_pins'],1)
        self.assertEqual(x['lut_table_ones'],2)
    def test_cell_and_net_names_not_features(self):
        a=fixture();b=copy.deepcopy(a);b['cells']['new']=b['cells'].pop('gate')
        for p in b['ports'].values():p['bits']=[n+10 for n in p['bits']]
        for p,bits in b['cells']['new']['connections'].items():
            b['cells']['new']['connections'][p]=[n+10 if isinstance(n,int) else n for n in bits]
        self.assertEqual(features(a),features(b))
    def test_constant_groups_ignore_structure(self):
        rows=[dict(constant=c,structure=s) for s in range(4) for c in [1,9,31,255]]
        groups=fold_ids(rows,'constant')
        for i in range(4):self.assertEqual(len({groups[i+4*s] for s in range(4)}),1)
        self.assertEqual(fold_ids(rows,'structure'),[s for s in range(4) for _ in range(4)])

if __name__=='__main__':unittest.main()
