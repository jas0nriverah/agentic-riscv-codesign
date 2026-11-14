import unittest
from unittest.mock import patch
from commuted_add_router import commuted_covered,infer_commuted

class CommutedAddition(unittest.TestCase):
    def test_commuted_forms(self):
        for f in ['add(addi(in0,1260),in1)','add(addi(in1,-7),slli(in0,5))']:
            self.assertTrue(commuted_covered(f))
    def test_exclusions(self):
        for f in ['add(in0,addi(in1,7))','add(addi(in0,7),in0)','add(addi(lui(65536),1260),in0)','add(addi(in0,7),srli(in1,5))','add(addi(in0,7),slli(in1,32))']:
            self.assertFalse(commuted_covered(f))
    def test_original_path_preserved(self):
        expected={'status':'estimate_only','predicted_cells':3}
        with patch('commuted_add_router.infer_targeted',return_value=expected) as old,patch('commuted_add_router.infer') as new:
            self.assertIs(infer_commuted({},None,'add(in0,addi(in1,7))',[0]*8),expected);new.assert_not_called();old.assert_called_once()
    def test_features_not_recomputed_or_swapped(self):
        vector=[1,2,3,4,5,6,7,8];model=object()
        with patch('commuted_add_router.infer',return_value={'status':'requires_measurement','predicted_cells':None}) as predict,patch('commuted_add_router.infer_targeted') as old:
            result=infer_commuted({},model,'add(addi(in0,7),in1)',vector)
            predict.assert_called_once_with(model,vector,64);old.assert_not_called()
            self.assertEqual(result['status'],'requires_measurement')

if __name__=='__main__':unittest.main()
