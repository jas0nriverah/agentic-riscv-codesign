"""Label-free RV32 constant/shift descriptors for the exact addition domain."""
from calibration_gate import predict
from chained_add_router import covered
from commuted_add_router import commuted_covered

def features(formula):
    if not (covered(formula) or commuted_covered(formula)):return [0,0,0,0,0]
    n=predict.parse_formula(formula)
    immediate,operand=(n.children[1],n.children[0]) if covered(formula) else n.children
    value=immediate.children[1].value & 0xffffffff
    trailing=(value & -value).bit_length()-1 if value else 32
    shift=operand.children[1].value if operand.value=='slli' else 0
    return [1,value.bit_count(),trailing,value>>31,shift]
