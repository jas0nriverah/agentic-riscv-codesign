"""Small label-free pre-LUT descriptor set; graph names are not features."""
from collections import Counter
from prelut_graph_features import directions

TYPES=['$_NOT_','$_XOR_','$_AND_','$_OR_','$_MUX_','$__ICE40_CARRY_WRAPPER','$lut']
COLUMNS=TYPES+['other_cells','constant_input_pins','one_input_pins','unique_input_nets','max_fanout','reused_input_pins','output_bits','unique_output_nets','constant_outputs','repeated_output_bits','lut_table_bits','lut_table_ones','lut_distinct_tables']


def features(module):
    counts=Counter(c['type'] for c in module['cells'].values())
    pins=[];tables=[]
    for c in module['cells'].values():
        for port,bits in c['connections'].items():
            if directions(c)[port]=='input':pins.extend(bits)
        if 'LUT' in c.get('parameters',{}):tables.append(c['parameters']['LUT'])
    nets=Counter(b for b in pins if isinstance(b,int))
    outputs=[b for p in module['ports'].values() if p['direction']=='output' for b in p['bits']]
    output_nets=[b for b in outputs if isinstance(b,int)]
    return ([counts[t] for t in TYPES]+[sum(n for t,n in counts.items() if t not in TYPES),
            sum(isinstance(b,str) for b in pins),pins.count('1'),len(nets),max(nets.values(),default=0),
            sum(n-1 for n in nets.values()),len(outputs),len(set(output_nets)),
            sum(isinstance(b,str) for b in outputs),len(output_nets)-len(set(output_nets)),
            sum(len(t) for t in tables),sum(t.count('1') for t in tables),len(set(tables))])
