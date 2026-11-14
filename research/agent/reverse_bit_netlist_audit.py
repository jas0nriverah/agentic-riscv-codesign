"""Explain consumed carry-prefix errors from archived mapping and packing evidence."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'reverse-bit-validation'


def audit(source=SOURCE, candidate="bit_model"):
    freeze = json.loads((source / 'packed-freeze.json').read_text())
    outcome = json.loads((source / 'outcome.json').read_text())
    rows = []
    with ZipFile(source / 'test-evidence.zip') as mapped, ZipFile(source / 'packing-evidence.zip') as packed:
        for i, formula in enumerate(freeze['formulas']):
            net = json.loads(mapped.read(f'labels/{i}/ice40-netlist.json'))
            counts = Counter(c['type'] for c in net['modules']['candidate']['cells'].values())
            net = json.loads(packed.read(f'test/labels/{i}/packed.json'))
            cells = [c for c in net['modules']['top']['cells'].values() if c['type'] == 'ICESTORM_LC']
            if len(cells) != outcome['packed_labels'][i]:
                raise ValueError(f'Packed label mismatch at {i}')
            carry = sum(int(c['parameters'].get('CARRY_ENABLE', '0'), 2) != 0 for c in cells)
            prediction = freeze['predictions'][candidate][i]
            rows.append(dict(index=i, formula=formula, mapped_cell_types=dict(sorted(counts.items())),
                             packed_logic_cells=len(cells), packed_carry_enabled=carry,
                             packed_noncarry=len(cells)-carry,
                             predicted=prediction, residual=prediction-len(cells)))
    return dict(scope='Consumed frozen validation: structural diagnosis only; no fit, new labels, or independent improvement claim.',
                source_sha256={name: sha256((source/name).read_bytes()).hexdigest() for name in
                               ['packed-freeze.json', 'outcome.json', 'test-evidence.zip', 'packing-evidence.zip']}, rows=rows)


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
