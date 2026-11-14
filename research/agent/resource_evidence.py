"""Revision-pinned, resource-typed evidence retrieval for historical training circuits."""
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import subprocess
from zipfile import ZipFile
from retrieve import ROOT

REVISION='71d3eff622812535ceeb82fe2ba4261d02122a09'

def blob(path):
    return subprocess.check_output(['git','show',f'{REVISION}:{path}'],cwd=ROOT)

@lru_cache(maxsize=1)
def inventory():
    revision=subprocess.check_output(['git','rev-parse',REVISION],cwd=ROOT,text=True).strip()
    baseline=json.loads(blob('research/agent/carry-baseline.json'))
    records={}
    for source in baseline['sources']:
        path=source['path']
        labels=json.loads(blob(path+'/labels.json'))
        with ZipFile(BytesIO(blob(path+'/raw-evidence.zip'))) as archive:
            hashes={sha256(archive.read(name)).hexdigest():name for name in archive.namelist()
                    if name.endswith(('metrics.json','ice40-netlist.json'))}
            for i,row in enumerate(labels):
                metrics=json.loads(archive.read(hashes[row['metrics_sha256']]))
                netlist=json.loads(archive.read(hashes[row['netlist_sha256']]))
                counts=Counter(c['type'] for c in netlist['modules']['candidate']['cells'].values())
                if metrics['formula']!=row['formula'] or counts['SB_LUT4']!=row['lut4'] or counts['SB_CARRY']!=row['carry']:
                    raise ValueError('Archived resource label mismatch')
                if metrics['ice40_carry_count']!=row['carry'] or metrics['ice40_lut4_count']!=row['lut4']:
                    raise ValueError('Metrics resource mismatch')
                value=dict(lut4=row['lut4'],carry=row['carry'],role='historical_training',
                           source=path+'/labels.json',pointer=f'/{i}',netlist_sha256=row['netlist_sha256'])
                if row['formula'] in records and any(records[row['formula']][k]!=value[k] for k in ('lut4','carry')):
                    raise ValueError('Conflicting repeated labels')
                records[row['formula']]=value
    return revision,records

def answer(formula, resource='lut4', cap=None):
    if resource not in ('lut4','carry','logic_cells') or (cap is not None and (type(cap) is not int or cap < 0)):
        raise ValueError('Invalid resource or budget')
    revision, records=inventory()
    row=records.get(formula)
    result=dict(revision=revision,formula=formula,resource=resource)
    if row is None: return dict(**result,status='outside_measured_inventory')
    result.update(evidence=row,physical_fit='unverified',usable_as_independent_evaluation=False)
    if resource=='logic_cells':
        result.update(status='lower_bound_only',lower_bound=max(row['lut4'],row['carry']))
        if cap is not None: result['budget_status']='exceeds_lower_bound' if result['lower_bound']>cap else 'requires_packing_validation'
    else:
        result.update(status='measured',value=row[resource])
        if cap is not None: result['budget_status']='fits_this_resource_only' if row[resource]<=cap else 'exceeds_this_resource'
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('formula',nargs='?')
    parser.add_argument('--resource',choices=['lut4','carry','logic_cells'],default='lut4')
    parser.add_argument('--cap',type=int)
    args=parser.parse_args()
    if args.cap is not None and args.cap<0: parser.error('cap must be nonnegative')
    if args.formula: result=answer(args.formula,args.resource,args.cap)
    else:
        revision, rows=inventory()
        result=dict(revision=revision,verified_formulas=len(rows),comparison_formulas=sum('slt' in f for f in rows),resources=['lut4','carry'])
    print(json.dumps(result,indent=2))
