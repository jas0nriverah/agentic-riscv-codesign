import unittest
from lut_semantics import classify,describe,semantic_counts

def cell(pins,table):return {'type':'$lut','parameters':{'WIDTH':format(len(pins),'032b'),'LUT':table},'connections':{'A':pins,'Y':[99]},'port_directions':{'A':'input','Y':'output'}}

class LutSemantics(unittest.TestCase):
    def test_truth_table_bit_order(self):
        self.assertEqual(classify(cell([2],'10')),'wire')
        self.assertEqual(classify(cell([2],'01')),'inverter')
    def test_literal_constants(self):
        self.assertEqual(classify(cell(['0',2,'0','0'],'0110100110010110')),'wire')
        self.assertEqual(classify(cell(['1',2,'0','0'],'0110100110010110')),'inverter')
    def test_repeated_nets(self):
        self.assertEqual(classify(cell([2,2],'0110')),'constant')
        self.assertEqual(classify(cell([2,2],'1000')),'wire')
    def test_real_logic(self):
        self.assertEqual(classify(cell([2,3],'0110')),'logic')
        self.assertEqual(classify(cell([2,3],'1000')),'logic')
    def test_input_renaming_invariant(self):
        self.assertEqual(classify(cell([30,4],'1010')),classify(cell([4,30],'1010')))
    def test_unknowns_rejected(self):
        for c in [cell(['x'],'10'),cell([2],'x1'),cell([True],'10'),cell([2],'1010')]:
            with self.assertRaises(ValueError):classify(c)
    def test_zero_width_constant(self):
        self.assertEqual(classify(cell([],'1')),'constant')

if __name__=='__main__':unittest.main()
