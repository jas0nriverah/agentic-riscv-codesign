"""Recover all original fitting netlists from local retained synthesis artifacts."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent/'recovered-training'

def run():
    frozen=ROOT/'results/feature-comparison/rows.json'; rows=json.loads(frozen.read_text())
    expected={r['formula']:r['lut4_count'] for r in rows}; found={}
    names=subprocess.check_output(['rg','--files','--no-ignore','generated','-g','metrics.json'],cwd=ROOT,text=True).splitlines()
    for name in sorted(names):
        path=ROOT/name
        try: metrics=json.loads(path.read_text())
        except (ValueError,OSError): continue
        formula=metrics.get('formula')
        if formula not in expected or formula in found: continue
        net=path.parent/'ice40-netlist.json'; rtl=path.parent/'candidate.v'
        if not net.exists() or not rtl.exists(): continue
        cells=json.loads(net.read_text()).get('modules',{}).get('candidate',{}).get('cells',{})
        counts=Counter(c['type'] for c in cells.values())
        if counts['SB_LUT4']!=expected[formula] or counts['SB_LUT4']!=metrics.get('ice40_lut4_count'): continue
        if counts['SB_CARRY']!=metrics.get('ice40_carry_count'): continue
        if sha256(rtl.read_bytes()).hexdigest()!=metrics.get('rtl_sha256'): continue
        found[formula]=(path,net,rtl,metrics,counts)
    if set(found)!=set(expected): raise ValueError(f'Missing {len(set(expected)-set(found))} fitting netlists')
    OUT.mkdir(exist_ok=True); records=[]
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as archive:
        for i,row in enumerate(rows):
            path,net,rtl,metrics,counts=found[row['formula']]
            hashes={}
            for file in (path,net,rtl):
                member=f'{i}/{file.name}'; data=file.read_bytes(); archive.writestr(member,data); hashes[member]=sha256(data).hexdigest()
            records.append(dict(index=i,formula=row['formula'],lut4=counts['SB_LUT4'],carry=counts['SB_CARRY'],original_metrics=str(path.relative_to(ROOT)),tool=metrics['tool'],members=hashes))
    result=dict(scope='Recovered original 1665 fitting netlists. Archived label/netlist/RTL consistency verified; no new functional or equivalence proof.',
                fitting_rows_sha256=sha256(frozen.read_bytes()).hexdigest(),scanned_metrics=len(names),recovered=len(records),
                evidence_sha256=sha256((OUT/'evidence.zip').read_bytes()).hexdigest(),rows=records)
    with (OUT/'manifest.json').open('x') as f: json.dump(result,f,indent=2); f.write('\n')
    print(json.dumps(dict(recovered=len(records),archive_bytes=(OUT/'evidence.zip').stat().st_size,tools=dict(Counter(r['tool'] for r in records)))))

if __name__=='__main__': run()
