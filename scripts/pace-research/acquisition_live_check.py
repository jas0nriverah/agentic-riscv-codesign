"""Replay the public rank-next interface against every archived budget-screen decision."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_acquisition import ROOT, STUDY, archive
from replay_selection_headroom import main as rank_cli


def check_live(predictions):
    fixture = STUDY / "build-acquisition/stage-costs.json"
    cases = json.loads(fixture.read_bytes())["programs"]
    stock = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    sweep = {(r["program"], r["formula"]): r for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    candidates = {c.identity: c for c in archive.public_inventory()}
    counts = dict(decisions=0, outstanding_requests=0, empty_shortlists=0)
    for program, ds in cases.items():
        for case in ds:
            expected = case["strict_cap_diagnostic"]
            args = ["rank-next", "--program", program, "--placement", str(archive.RESULTS / "placeability.csv"),
                    "--base217-budget-screen", str(predictions), "--stock-cycles", stock[program]["cycles"],
                    "--cap", str(case["cap"]), "--builds", str(case["allowance"])]
            # Published clocks are rounded. Pass only the score from a verified archive receipt
            # via the existing historical-score interface. Fresh runs use --stock-baseline.
            history = []
            with TemporaryDirectory() as tmp:
                for step in range(len(expected["stages"]) + 1):
                    path = Path(tmp) / f"{step}.json"
                    args_now = [*args, "--output", str(path)]
                    if history:
                        past = Path(tmp) / "paid.json"
                        past.write_text(json.dumps(history))
                        args_now += ["--attempts", str(past)]
                    rank_cli(args_now)
                    decision = json.loads(path.read_bytes())
                    if step == len(expected["stages"]):
                        if (decision["status"] != "complete" or decision["requests_already_made"] != step
                                or decision["observed_best_speedup"] != expected["best"]):
                            raise ValueError(f"Terminal decision mismatch for {program}")
                        counts["decisions"] += 1
                        counts["empty_shortlists"] += step == 0
                        continue
                    if decision["status"] != "request_build":
                        raise ValueError(f"Missing request for {program}")
                    c = candidates[decision["next_request"]["candidate_id"]]
                    r = archive.open_build(c, sweep[c.program, c.formula], stock)
                    if r["build"] != expected["stages"][step]["core"]:
                        raise ValueError(f"Charged core mismatch for {program}")
                    counts["outstanding_requests"] += 1
                    history.append({k: r[k] for k in ("candidate_id", "verified", "lut_delta", "speedup")})
    return dict(live_policy="base217_budget_screen", predictions_sha256=archive.digest(predictions.read_bytes()),
                stage_costs_sha256=archive.digest(fixture.read_bytes()), **counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("predictions", type=Path)
    print(json.dumps(check_live(p.parse_args().predictions), indent=2))
