"""Experimental immutable expert selection, followed by explicit range abstention."""
from calibration_gate import predict
from prelut_selective_inference import infer


def domain(formula):
    node=predict.parse_formula(formula)
    def input_dependent(n):
        return n.value in ('in0','in1') or any(input_dependent(c) for c in n.children)
    def contains_reverse_sub(n):
        if n.value=='sub' and len(n.children)==2:
            left,right=n.children
            if not input_dependent(left) and input_dependent(right):return True
        return any(contains_reverse_sub(c) for c in n.children)
    return 'reverse_subtraction' if contains_reverse_sub(node) else 'expanded_arithmetic'


def infer_routed(models,formula,vector,cap):
    selected=domain(formula)
    # No switch to the other expert when this expert abstains.
    response=infer(models[selected],vector,cap)
    return dict(response,expert=selected,scope='Structural family routing plus coordinate ranges; neither is a calibrated support guarantee.')
