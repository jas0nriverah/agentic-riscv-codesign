import unittest
from unittest.mock import patch
from semantic_add_comparison import candidate_response

class SemanticRouting(unittest.TestCase):
    def test_outside_domain_keeps_raw_features(self):
        raw=[1]*8;semantic=[2]*8;expected={'status':'estimate_only','predicted_cells':5}
        with patch('semantic_add_comparison.infer_commuted',return_value=expected) as old,patch('semantic_add_comparison.infer') as new:
            self.assertIs(candidate_response({},None,None,'mul(in0,in1)',raw,semantic),expected)
            old.assert_called_once_with({},None,'mul(in0,in1)',raw);new.assert_not_called()
    def test_both_addition_orders_use_semantic_features(self):
        for formula in ['add(in0,addi(in1,7))','add(addi(in0,7),in1)']:
            raw=[1]*8;semantic=[2]*8;model=object()
            with patch('semantic_add_comparison.infer',return_value={'status':'estimate_only','predicted_cells':4}) as new:
                r=candidate_response({},None,model,formula,raw,semantic)
                new.assert_called_once_with(model,semantic,64);self.assertEqual(r['expert'],'semantic_addition')
    def test_semantic_abstention_not_hidden(self):
        with patch('semantic_add_comparison.infer',return_value={'status':'requires_measurement','predicted_cells':None}),patch('semantic_add_comparison.infer_commuted') as fallback:
            r=candidate_response({},None,None,'add(in0,addi(in1,7))',[1]*8,[2]*8)
            self.assertEqual(r['status'],'requires_measurement');fallback.assert_not_called()

if __name__=='__main__':unittest.main()
