"""Fresh parameter test after consuming the earlier packed panel as training coverage."""
import argparse
import packed_validation as trial

trial.trial.OUT=trial.HERE/'packed-expansion'
trial.trial.WORK=trial.trial.ROOT/'generated/packed-expansion'

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('stage',choices=['prepare','freeze','measure']); args=p.parse_args()
    if args.stage=='prepare':
        trial.prepare()
        trial.trial.save('expansion-plan.json',dict(training_source='research/agent/packed-validation/outcome.json',added_rows=16,total_packed_training_rows=288,fits=4,workers=1,target_syntheses=16,pack_jobs=16,scope='New parameters within the four earlier validation templates. Earlier validation is now consumed training data.'))
    elif args.stage=='freeze': trial.freeze(expanded=True)
    else: trial.measure()
