"""Build broader consumed pre-LUT feature corpus with bounded partial synthesis."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from zipfile import ZipFile,ZIP_DEFLATED
from prelut_compact_features import features as compact, COLUMNS
from prelut_graph_features import features as graph

HERE=Path(__file__).resolve().parent
OUT=HERE/'prelut-development-corpus'
WORK=HERE.parents[1]/'generated/prelut-development-corpus'

def main():
    OUT.mkdir(exist_ok=True);WORK.mkdir(parents=True,exist_ok=True)
    if (OUT/'outcome.json').exists():raise ValueError('Preserve existing corpus')
    binary=Path(shutil.which('yosys')).resolve()
    old=json.loads((HERE/'reverse-mapping-probe/outcome.json').read_text())
    if sha256(binary.read_bytes()).hexdigest()!=old['binary_sha256']:raise ValueError('Yosys changed')
    rows=[];sources={str(path.relative_to(HERE)):sha256(path.read_bytes()).hexdigest() for path in [HERE/'reverse-mapping-probe/evidence.zip',HERE/'prelut_graph_features.py',HERE/'prelut_compact_features.py']};started=time.monotonic();runs=0
    with ZipFile(OUT/'evidence.zip','x',ZIP_DEFLATED) as evidence:
        for panel,stage in [('reverse-sub-coverage','train'),('reverse-sub-coverage','test'),('reverse-bit-validation','test'),('reverse-regime-validation','test')]:
            folder=HERE/panel
            plan=json.loads((folder/'plan.json').read_text())
            forms=plan[stage]
            labelpath=folder/('training.json' if stage=='train' else 'outcome.json')
            lab=json.loads(labelpath.read_text())
            labels=[r['packed_logic_cells'] for r in lab['training']] if stage=='train' else lab['packed_labels']
            for path in [folder/'plan.json',labelpath,folder/f'{stage}-evidence.zip']:
                sources[str(path.relative_to(HERE))]=sha256(path.read_bytes()).hexdigest()
            with ZipFile(folder/f'{stage}-evidence.zip') as rtl:
                for i,(formula,y) in enumerate(zip(forms,labels,strict=True)):
                    name=f'{panel}-{stage}-{i}';work=WORK/name;work.mkdir(exist_ok=True)
                    if panel=='reverse-regime-validation':
                        with ZipFile(HERE/'reverse-mapping-probe/evidence.zip') as prior:
                            raw=prior.read(f'{i}/gates.json')
                    else:
                        (work/'candidate.v').write_bytes(rtl.read(f'labels/{i}/candidate.v'))
                        script='read_verilog candidate.v\nsynth_ice40 -top candidate -run begin:map_ffs\nselect candidate\nwrite_json -selected gates.json\n'
                        (work/'probe.ys').write_text(script)
                        r=subprocess.run([str(binary),'-Q','-T','-s','probe.ys'],cwd=work,capture_output=True,text=True,timeout=15)
                        (work/'probe.log').write_text(r.stdout+r.stderr)
                        if r.returncode:raise RuntimeError(r.stderr)
                        runs+=1;raw=(work/'gates.json').read_bytes()
                        for item in ['candidate.v','probe.ys','probe.log']:evidence.write(work/item,f'{name}/{item}')
                    evidence.writestr(f'{name}/gates.json',raw)
                    module=json.loads(raw)['modules']['candidate']
                    rows.append(dict(formula=formula,label=y,panel=panel,stage=stage,structure=i//4,
                                     constant=int(re.search(r'addi\(0,(-?\d+)\)',formula).group(1))&0xffffffff,
                                     compact=compact(module),graph=graph(module)))
    if len({r['formula'] for r in rows})!=64:raise ValueError('Duplicate formulas')
    result=dict(scope='64 consumed development circuits; no fresh labels or independent evaluation.',rows=rows,
                columns=COLUMNS,source_sha256=sources,binary_sha256=old['binary_sha256'],partial_runs=runs,
                reused_netlists=16,seconds=time.monotonic()-started,workers=1)
    with (OUT/'outcome.json').open('x') as f:json.dump(result,f,separators=(',',':'))
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_sha256')},indent=2))

if __name__=='__main__':main()
