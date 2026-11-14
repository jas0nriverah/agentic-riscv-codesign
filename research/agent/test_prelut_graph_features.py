import copy
import unittest
from prelut_graph_features import features, directions


def fixture():
    return dict(ports=dict(a=dict(direction='input',bits=[1]),result=dict(direction='output',bits=[3])),
        cells={'gate':dict(type='$lut',parameters={'LUT':'0110'},port_directions={'A':'input','Y':'output'},connections={'A':[1,'0'],'Y':[3]})})

class GraphFeatures(unittest.TestCase):
    def test_name_net_and_attribute_invariance(self):
        a=fixture();b=copy.deepcopy(a);b['cells']['renamed']=b['cells'].pop('gate')
        b['cells']['renamed']['attributes']={'src':'unrelated/path'}
        for p in b['ports'].values():p['bits']=[x+100 if isinstance(x,int) else x for x in p['bits']]
        for c in b['cells'].values():
            c['connections']={p:[x+100 if isinstance(x,int) else x for x in bits] for p,bits in c['connections'].items()}
        self.assertEqual(features(a),features(b))
    def test_constant_and_wiring_change_features(self):
        a=fixture();b=copy.deepcopy(a);b['cells']['gate']['connections']['A'][1]='1'
        self.assertNotEqual(features(a),features(b))
        b=copy.deepcopy(a);b['ports']['result']['bits']=[1]
        self.assertNotEqual(features(a),features(b))
    def test_missing_direction_schema_fails_closed(self):
        self.assertEqual(directions(dict(type='$__ICE40_CARRY_WRAPPER',connections={'CO':[1]}))['CO'],'output')
        with self.assertRaisesRegex(ValueError,'Unknown carry-wrapper'):
            directions(dict(type='$__ICE40_CARRY_WRAPPER',connections={'BAD':[1]}))
        with self.assertRaisesRegex(ValueError,'Missing port directions'):
            directions(dict(type='unknown',connections={}))
    def test_undriven_rejected(self):
        a=fixture();a['cells']['gate']['connections']['A'][0]=99
        with self.assertRaisesRegex(ValueError,'Undriven'):features(a)
    def test_multiple_drivers_rejected(self):
        a=fixture();a['cells']['second']=copy.deepcopy(a['cells']['gate'])
        with self.assertRaisesRegex(ValueError,'Multiple drivers'):features(a)

if __name__=='__main__':unittest.main()
