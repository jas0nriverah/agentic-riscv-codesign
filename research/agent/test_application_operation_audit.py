import sys
from collections import Counter
import unittest
from application_operation_audit import distinct_operations,ROOT
from comparator_expert import applies
sys.path.insert(0,str(ROOT/'src'))
from candidates import extractCandidates

class OperationAudit(unittest.TestCase):
    def test_real_extractor_limit_excludes_five_operation_specialist(self):
        # Dead temporaries must be overwritten: the extractor conservatively treats block-end registers as live outputs.
        instructions=[('addi',3,1,None,7),('addi',4,2,None,42),('sltiu',4,4,None,3),('sltiu',4,4,None,1),('or',7,3,4,None),('addi',3,0,None,0),('addi',4,0,None,0)]
        program={4*i:dict(op=op,rd=rd,rs1=a,rs2=b,imm=k,symbol='example') for i,(op,rd,a,b,k) in enumerate(instructions)}
        def candidates(n):return extractCandidates(program,Counter({pc:1 for pc in program}),{0},n)
        self.assertFalse(any(applies(r['formula']) for r in candidates(4)))
        eligible=[r for r in candidates(5) if applies(r['formula'])]
        self.assertTrue(eligible)
        self.assertTrue(all(r['size']==5 for r in eligible))
    def test_shared_nodes_not_double_counted(self):
        self.assertEqual(distinct_operations('or(addi(in0,7),sltiu(sltiu(addi(in1,42),3),1))'),5)
        self.assertEqual(distinct_operations('or(addi(in0,7),sltiu(sltiu(addi(in0,7),3),1))'),4)

if __name__=='__main__':unittest.main()
