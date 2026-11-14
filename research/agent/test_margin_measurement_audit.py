import unittest
from margin_measurement_audit import select,evaluate
class MeasurementTest(unittest.TestCase):
    def test_priorities(self):
        predictions=[65,55,None]
        self.assertEqual(select(predictions,64,10,'boundary',1),[0])
        self.assertEqual(select(predictions,64,10,'unresolved_first',1),[1])
        self.assertEqual(select(predictions,64,10,'unresolved_first',2),[1,2])
    def test_budget(self):
        self.assertEqual(select([1,2],64,1,'boundary',0),[])
        self.assertEqual(len(select([1,2],64,1,'boundary',4)),2)
        with self.assertRaises(ValueError):select([1],64,1,'boundary',True)
    def test_unresolved_not_correct(self):
        result=evaluate([(55,80),(65,60),(None,4)],64,10,[0])
        self.assertEqual(result['measured'],1)
        self.assertEqual(result['false_reject'],1)
        self.assertEqual(result['unresolved'],1)
        self.assertEqual(result['automatic_accept'],0)
    def test_label_changes_cannot_change_selection(self):
        rows=[(55,80),(65,60)]
        original=select([p for p,y in rows],64,10,'unresolved_first',1)
        rows=[(p,999) for p,y in rows]
        self.assertEqual(original,select([p for p,y in rows],64,10,'unresolved_first',1))
