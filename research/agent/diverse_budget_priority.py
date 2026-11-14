"""One boundary-priority selection per exact structural symmetry class."""
from budget_priority import select,CAPS
from calibration_gate import predict

def symmetry_key(formula):
    root=predict.parse_formula(formula)
    def render(node,swap):
        value=str(node.value)
        if swap and value in ('in0','in1'):value='in1' if value=='in0' else 'in0'
        children=[render(c,swap) for c in node.children]
        if value in ('add','mul','and','or','xor'):children.sort()
        return value+('('+','.join(children)+')' if children else '')
    return min(render(root,False),render(root,True))

def choose(candidates,k=4,caps=CAPS):
    # Reuse validation and the original score; only diversity constraint changes.
    ordered=select(candidates,len(candidates),caps)
    if type(k) is not int or not 0<=k<=len(candidates):raise ValueError('Invalid measurement budget')
    chosen=[];seen=set()
    for row in ordered:
        key=symmetry_key(row['formula'])
        if key in seen:continue
        seen.add(key)
        if len(chosen)<k:chosen.append(dict(**row,symmetry_key=key))
    return dict(selected=chosen,requested=k,selected_count=len(chosen),unique_classes=len(seen),underfilled=len(chosen)<k,
                limitation='Diversity grouping only. Do not copy hardware labels between grouped formulas; functional symmetry is not proof of identical synthesis cost.')
