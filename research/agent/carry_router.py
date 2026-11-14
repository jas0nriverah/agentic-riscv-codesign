"""Comparison-aware carry routing; all non-comparison formulas preserve control."""
from calibration_gate import predict

COMPARISONS={'slt','slti','sltu','sltiu'}

def uses_comparison(formula):
    def visit(node):
        return node.value in COMPARISONS or any(visit(child) for child in node.children)
    return visit(predict.parse_formula(formula))

def route(formulas, control, coverage):
    if not len(formulas)==len(control)==len(coverage): raise ValueError('Mismatched prediction lengths')
    return [new if uses_comparison(f) else old for f,old,new in zip(formulas,control,coverage)]
