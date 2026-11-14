"""Experimental targeted addition expert; original routing outside exact syntax."""
from calibration_gate import predict
from prelut_domain_router import infer_routed
from prelut_selective_inference import infer


def covered(formula):
    n=predict.parse_formula(formula)
    if n.value!='add' or len(n.children)!=2:return False
    left,right=n.children
    if left.value=='slli' and len(left.children)==2:
        left,shift=left.children
        if type(shift.value) is not int or shift.children or not 0<=shift.value<32:return False
    if left.children or left.value not in ('in0','in1'):return False
    if right.value!='addi' or len(right.children)!=2:return False
    operand,constant=right.children
    return not operand.children and operand.value in ('in0','in1') and operand.value!=left.value and not constant.children and type(constant.value) is int


def infer_targeted(original,addition_model,formula,vector,cap=64):
    if not covered(formula):return infer_routed(original,formula,vector,cap)
    response=infer(addition_model,vector,cap)
    return dict(response,expert='chained_addition',scope='Exact input/shift plus independent input/immediate syntax; coordinate ranges are not calibrated support.')
