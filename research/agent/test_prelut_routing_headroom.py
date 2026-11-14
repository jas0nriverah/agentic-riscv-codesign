import unittest
from prelut_routing_headroom import best

def response(p):return dict(status='estimate_only' if p is not None else 'requires_measurement',predicted_cells=p)

class Headroom(unittest.TestCase):
    def test_oracle_uses_labels_not_deployable(self):
        a,b=response(33),response(35)
        self.assertIs(best(a,b,35,True),b)
        self.assertIs(best(a,b,33,True),a)
    def test_tie_preserves_reference(self):
        a,b=response(33),response(35);self.assertIs(best(a,b,34,True),a)
    def test_budget_restriction_differs_from_unconstrained(self):
        a,b=response(32),response(33)
        self.assertIs(best(a,b,33,True),a);self.assertIs(best(a,b,33,False),b)
    def test_no_abstention_as_zero_or_alternate_fallback(self):
        for a,b in [(response(None),response(2)),(response(2),response(None))]:
            self.assertIs(best(a,b,2,True),a)

if __name__=='__main__':unittest.main()
