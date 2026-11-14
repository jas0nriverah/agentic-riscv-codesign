import unittest
from unittest.mock import patch
import resource_evidence as tool

class ResourceContract(unittest.TestCase):
    def test_lower_bound_cannot_confirm_physical_fit(self):
        with patch.object(tool,'inventory',return_value=('revision',{'f':dict(lut4=1,carry=61,role='historical_training')})):
            lut=tool.answer('f','lut4',32)
            self.assertEqual(lut['budget_status'],'fits_this_resource_only')
            self.assertEqual(lut['physical_fit'],'unverified')
            self.assertFalse(lut['usable_as_independent_evaluation'])
            self.assertEqual(tool.answer('f','logic_cells',32)['budget_status'],'exceeds_lower_bound')
            self.assertEqual(tool.answer('f','logic_cells',64)['budget_status'],'requires_packing_validation')
    def test_unknown_formula_and_invalid_requests(self):
        with patch.object(tool,'inventory',return_value=('revision',{})):
            self.assertEqual(tool.answer('unknown')['status'],'outside_measured_inventory')
        for resource,cap in [('total_area',32),('lut4',-1),('carry',True)]:
            with self.assertRaises(ValueError): tool.answer('f',resource,cap)

if __name__=='__main__': unittest.main()
