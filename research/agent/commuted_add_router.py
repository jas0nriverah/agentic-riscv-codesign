"""Label-blind syntactic extension for commuted targeted additions."""
from chained_add_router import covered,infer_targeted
from calibration_gate import predict
from prelut_selective_inference import infer


def commuted_covered(formula):
    n=predict.parse_formula(formula)
    if n.value!='add' or len(n.children)!=2:return False
    immediate,operand=n.children
    if immediate.value!='addi' or len(immediate.children)!=2:return False
    source,constant=immediate.children
    if operand.value=='slli' and len(operand.children)==2:
        operand,shift=operand.children
        if type(shift.value) is not int or shift.children or not 0<=shift.value<32:return False
    return (not operand.children and operand.value in ('in0','in1') and not source.children and source.value in ('in0','in1')
        and source.value!=operand.value and type(constant.value) is int and not constant.children)


def infer_commuted(original,addition,formula,vector,cap=64):
    if not commuted_covered(formula):return infer_targeted(original,addition,formula,vector,cap)
    # Keep original formula's synthesis features. No presumed netlist equivalence.
    response=infer(addition,vector,cap)
    return dict(response,expert='chained_addition',scope='Commuted exact input/shift and independent input/immediate syntax; label-blind extension, not calibrated support.')
