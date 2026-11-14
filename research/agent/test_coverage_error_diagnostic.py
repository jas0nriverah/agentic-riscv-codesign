import unittest
from coverage_error_diagnostic import diagnose
class Diagnostic(unittest.TestCase):
    def rows(self):return [dict(formula=f'f{i}',support=i,measured=10,prediction=10+i) for i in range(5)]
    def test_selection_independent_of_labels_and_order(self):
        rows=self.rows();before=diagnose(rows,2)['selected_formulas']
        for row in rows:row['measured']=1000-row['support']
        self.assertEqual(before,diagnose(list(reversed(rows)),2)['selected_formulas'])
    def test_random_expectation_and_oracle(self):
        d=diagnose(self.rows(),2)
        self.assertEqual(d['total_absolute_error'],10)
        self.assertEqual(d['expected_uniform_random_capture'],4)
        self.assertEqual(d['oracle_capture'],7)
        self.assertEqual(d['captured_absolute_error'],1)
    def test_zero_error_has_no_fraction(self):
        rows=self.rows()
        for row in rows:row['prediction']=row['measured']
        self.assertIsNone(diagnose(rows)['captured_error_fraction'])
if __name__=='__main__':unittest.main()
