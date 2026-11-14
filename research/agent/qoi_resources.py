"""Audit archived QOI resource vectors without new synthesis or model fitting."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent

def audit():
    rows = []
    for cohort in ('qoi-pilot', 'qoi-remaining'):
        folder = ROOT / cohort
        freeze = json.loads((folder / 'freeze.json').read_text())
        outcome = json.loads((folder / 'outcome.json').read_text())
        assert sha256((folder / 'freeze.json').read_bytes()).hexdigest() == outcome['freeze_sha256']
        assert sha256((folder / 'evidence.zip').read_bytes()).hexdigest() == outcome['evidence_sha256']
        with ZipFile(folder / 'evidence.zip') as archive:
            for i, formula in enumerate(freeze['formulas']):
                netlist = json.loads(archive.read(f'labels/{i}/ice40-netlist.json'))
                counts = Counter(c['type'] for c in netlist['modules']['candidate']['cells'].values())
                metrics = json.loads(archive.read(f'labels/{i}/metrics.json'))
                lut, carry = counts['SB_LUT4'], counts['SB_CARRY']
                assert lut == outcome['labels'][i] == metrics['ice40_lut4_count']
                assert carry == metrics['ice40_carry_count']
                assert set(counts) <= {'SB_LUT4', 'SB_CARRY'}
                rows.append(dict(cohort=cohort, formula=formula, lut4=lut, carry=carry,
                                 mapped_lc_lower_bound=max(lut, carry),
                                 predicted_lut4=freeze['predictions']['disagreement'][i]))
    return dict(scope='Mapped-resource lower bound only. Packing, placement, routing and timing remain unmeasured. LUT4 predictions are not logic-cell predictions.',
                circuits=len(rows), carry_exceeds_lut=sum(r['carry'] > r['lut4'] for r in rows),
                caps={cap:dict(lut_label_fits_but_lower_bound_exceeds=sum(r['lut4'] <= cap < r['mapped_lc_lower_bound'] for r in rows),
                               lut_predictor_accepts_but_lower_bound_exceeds=sum(r['predicted_lut4'] <= cap < r['mapped_lc_lower_bound'] for r in rows))
                      for cap in (32, 64, 128)}, rows=rows)

if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
