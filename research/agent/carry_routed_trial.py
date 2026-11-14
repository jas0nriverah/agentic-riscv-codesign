"""Prospective parameter follow-up for deterministic comparison routing."""
import argparse
import carry_transfer as transfer

trial=transfer.trial
trial.OUT=transfer.SOURCE.parent/'carry-routed'
trial.WORK=trial.ROOT/'generated/carry-routed'

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['prepare','freeze','test'])
    stage=parser.parse_args().stage
    if stage=='prepare': transfer.prepare()
    elif stage=='freeze': trial.freeze(comparison_route=True)
    else: trial.evaluate()
