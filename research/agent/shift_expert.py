"""Structural applicability boundary for the measured direct-input shift family."""
from calibration_gate import predict

def applies(formula):
    node=predict.parse_formula(formula)
    if node.value not in ('sll','srl','sra'):return False
    data,count=node.children
    return data.value in ('in0','in1') and not data.children and count.value=='addi' and count.children[0].value in ('in0','in1') and not count.children[0].children and isinstance(count.children[1].value,int)

def route(forms,control,coverage):
    if len(forms)!=len(control) or len(forms)!=len(coverage):raise ValueError('Mismatched lengths')
    return [b if applies(f) else a for f,a,b in zip(forms,control,coverage)]
