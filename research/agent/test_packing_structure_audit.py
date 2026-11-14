import unittest
from packing_structure_audit import describe
class PackingTest(unittest.TestCase):
    def test_counts_are_disjoint(self):
        m={'cells':{'a':{'type':'ICESTORM_LC','parameters':{'CARRY_ENABLE':'1','DFF_ENABLE':'0','LUT_INIT':'0000'}},'b':{'type':'ICESTORM_LC','parameters':{'CARRY_ENABLE':'0','DFF_ENABLE':'1'}},'c':{'type':'SB_IO','parameters':{}}}}
        r=describe(m)
        self.assertEqual(r['total'],2)
        self.assertEqual(r['carry_enabled'],1)
        self.assertEqual(r['carry_disabled'],1)
        self.assertEqual(r['dff_enabled'],1)
        self.assertEqual(r['carry_lut_inits'],{'0000':1})
    def test_empty(self):self.assertEqual(describe({'cells':{}})['total'],0)
