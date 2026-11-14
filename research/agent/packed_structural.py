"""Fresh composition transfer for the unchanged 288-row packed-cell model."""
import argparse
import packed_validation as trial

trial.trial.OUT=trial.HERE/'packed-structural'
trial.trial.WORK=trial.trial.ROOT/'generated/packed-structural'
trial.PATTERNS=[
    'xor(sltiu(addi(in0,{}),5),sltiu(in1,3))',
    'add(slli(sub(in0,in1),3),addi(in1,{}))',
    'sub(in0,srai(in1,{}))',
    'xor(in0,andi(in1,{}))',
]

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('stage',choices=['prepare','freeze','measure']); args=p.parse_args()
    if args.stage=='prepare':
        trial.prepare()
        trial.trial.save('transfer-plan.json',dict(training_source='research/agent/packed-validation/outcome.json',total_packed_training_rows=288,fits=4,workers=1,target_syntheses=16,pack_jobs=16,scope='Four changed operator compositions; no additional training labels. Four-fit limit supersedes inherited generic plan text.'))
    elif args.stage=='freeze': trial.freeze(expanded=True)
    else: trial.measure()
