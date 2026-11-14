import unittest
from panel_margin_audit import margin,decide,evaluate

class MarginTest(unittest.TestCase):
    def test_held_out_labels_do_not_change_margin(self):
        panels={'a':[(10,15),(None,100)],'b':[(10,999)]}
        self.assertEqual(margin(panels,'b'),5)
        panels['b']=[(10,1)]
        self.assertEqual(margin(panels,'b'),5)
    def test_no_calibration(self):
        with self.assertRaises(ValueError):margin({'a':[(1,2)]},'a')
    def test_boundary_and_abstention(self):
        self.assertEqual(decide(60,64,4),'accept')
        self.assertEqual(decide(60,64,5),'unresolved')
        self.assertEqual(decide(65,64,5),'reject')
        self.assertEqual(decide(None,64,0),'unresolved')
    def test_margin_does_not_create_rejections(self):
        rows=[(60,70),(65,60),(None,10)]
        a=evaluate(rows,64,0);b=evaluate(rows,64,10)
        self.assertEqual(a['false_reject'],b['false_reject'])
        self.assertEqual(b['false_accept'],0)
        self.assertEqual(b['unresolved'],2)
    def test_invalid(self):
        for p,c,b in [(float('nan'),64,0),(1,True,0),(1,64,-1)]:
            with self.assertRaises(ValueError):decide(p,c,b)
