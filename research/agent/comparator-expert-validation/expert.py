"""Exploratory structural routing for transformed-input nested comparators."""
from calibration_gate import predict

def input_offset(node):
    return node.value=='addi' and len(node.children)==2 and node.children[0].value in ('in0','in1') and not node.children[0].children and type(node.children[1].value) is int

def predicate(node):
    if node.value!='sltiu' or len(node.children)!=2 or node.children[1].value!=1:return False
    inner=node.children[0]
    return inner.value=='sltiu' and len(inner.children)==2 and type(inner.children[1].value) is int and 0<inner.children[1].value<2**32 and input_offset(inner.children[0])

def applies(formula):
    node=predict.parse_formula(formula)
    if node.value not in ('or','xor') or len(node.children)!=2:return False
    a,b=node.children
    return (input_offset(a) and predicate(b)) or (input_offset(b) and predicate(a))

def route(forms,control,coverage):
    if len(forms)!=len(control) or len(forms)!=len(coverage):raise ValueError('Mismatched prediction lengths')
    return [b if applies(f) else a for f,a,b in zip(forms,control,coverage)]
