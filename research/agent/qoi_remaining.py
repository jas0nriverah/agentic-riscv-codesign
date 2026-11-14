"""Evaluate every remaining exact-new QOI formula with the unchanged acquisition policy."""
import argparse
import shutil
import qoi_application as trial

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['freeze', 'measure'])
    parser.add_argument('--prefix', default='riscv-none-elf-')
    args = parser.parse_args()
    trial.OUT = trial.OUT.parent / 'qoi-remaining'
    trial.WORK = trial.ROOT / 'generated/qoi-remaining'
    trial.WORK.mkdir(parents=True, exist_ok=True)
    if args.stage == 'freeze':
        shutil.copyfile(trial.OUT.parent / 'qoi-pilot/qoi.h', trial.WORK / 'qoi.h')
        trial.freeze(args.prefix, limit=None)
    else:
        trial.measure()
