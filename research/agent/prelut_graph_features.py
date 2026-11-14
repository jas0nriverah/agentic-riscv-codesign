"""Bounded, label-free port-aware graph fingerprints of pre-LUT netlists."""
from hashlib import sha256
import json

BINS = 256
ROUNDS = 2


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def directions(cell):
    if 'port_directions' in cell:
        return cell['port_directions']
    if cell['type'] == '$__ICE40_CARRY_WRAPPER':
        # Port schema from the installed ice40/abc9_model.v module declaration.
        schema = {'A':'input','B':'input','CI':'input','I0':'input','I3':'input','CO':'output','O':'output'}
        if not set(cell['connections']) <= set(schema):
            raise ValueError('Unknown carry-wrapper port')
        return schema
    raise ValueError('Missing port directions for '+cell['type'])


def features(module):
    cells = module['cells']
    if len(cells) > 10000:
        raise ValueError('Graph exceeds bounded extractor size')
    drivers = {}
    def add_driver(bit, driver):
        if isinstance(bit, str):
            raise ValueError('Constant cannot be driven')
        if bit in drivers:
            raise ValueError('Multiple drivers are unsupported')
        drivers[bit] = driver
    for name, port in sorted(module['ports'].items()):
        if port['direction'] not in ('input', 'output'):
            raise ValueError('Inout boundary unsupported')
        if port['direction'] == 'input':
            for index, bit in enumerate(port['bits']):
                add_driver(bit, ('input', name, index))
    labels = {}
    for name, cell in cells.items():
        labels[name] = digest([cell['type'], cell.get('parameters', {})])
        for port, bits in cell['connections'].items():
            direction = directions(cell)[port]
            if direction not in ('input', 'output'):
                raise ValueError('Inout cell unsupported')
            if direction == 'output':
                for index, bit in enumerate(bits):
                    add_driver(bit, ('cell', name, port, index))
    def source(bit, current):
        if isinstance(bit, str):
            if bit not in ('0','1','x','z'):
                raise ValueError('Invalid constant')
            return ('constant', bit)
        if bit not in drivers:
            raise ValueError('Undriven net unsupported')
        driver = drivers[bit]
        return ('cell', current[driver[1]], *driver[2:]) if driver[0] == 'cell' else driver
    vector = [0] * (BINS * (ROUNDS+2))
    def record(stage, value):
        bucket = int(digest(value)[:16], 16) % BINS
        vector[stage*BINS+bucket] += 1
    for label in labels.values(): record(0, label)
    for round_id in range(1, ROUNDS+1):
        new = {}
        for name, cell in cells.items():
            incoming = [(port, [source(bit, labels) for bit in bits])
                        for port, bits in sorted(cell['connections'].items())
                        if directions(cell)[port] == 'input']
            new[name] = digest([labels[name], incoming])
        labels = new
        for label in labels.values(): record(round_id, label)
    for name, port in sorted(module['ports'].items()):
        if port['direction'] == 'output':
            for index, bit in enumerate(port['bits']):
                record(ROUNDS+1, [name, index, source(bit, labels)])
    return vector
