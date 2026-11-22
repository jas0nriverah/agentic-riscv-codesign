"""Replay the first public-stock request before and after signed-16 admission."""
import argparse
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_hardware_shortlist as archive
from replay_selection_headroom import main as live

STUDY = ROOT / "results/cpu-node-pace"
POLICIES = ("frequency", "ordinary_cycle_first", "cycle_first_with_serial")


def replay(sites):
    predictions = STUDY / "build-acquisition/base-predictions.json"
    placed = archive.rows(archive.RESULTS / "placeability.csv")
    stock = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    trials = {}
    pins = {}
    with TemporaryDirectory() as tmp:
        inventory = Path(tmp) / "placement.csv"
        for name in sorted({r["program"] for r in placed}):
            proof = sites / f"{name}.json"
            doc = json.loads(proof.read_bytes())
            binding = json.loads((STUDY / f"early-capture/transfer/{name}.json").read_bytes())
            if (doc["program"] != name or doc["stock_flat_sha256"] != binding["stock_flat_sha256"]
                    or doc["timed_pcs_sha256"] != binding["stock_roi_pcs_sha256"]
                    or int(stock[name]["cycles"]) != binding["stock_cpu"]["window_cycles"]):
                raise ValueError(f"Unmatched placement and stock proof for {name}")
            pins[name] = archive.digest(proof.read_bytes())
            context = {k: doc[k] for k in ("stock_flat_sha256", "timed_pcs_sha256")}
            with inventory.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=[*placed[0], *context])
                writer.writeheader()
                writer.writerows({**r, **context} for r in placed if r["program"] == name)
            trials[name] = []
            for cap in archive.CAPS:
                case = {"cap": cap, "attempt_allowance": 1}
                for policy in POLICIES:
                    dest = Path(tmp) / f"{name}-{cap}-{policy}.json"
                    args = ["rank-next", "--program", name, "--placement", str(inventory),
                            "--stock-cycles", stock[name]["cycles"], "--cap", str(cap), "--builds", "1",
                            "--output", str(dest)]
                    if policy != "ordinary_cycle_first":
                        args += ["--signed16-sites", str(proof)]
                    args += (["--placement-frequency"] if policy == "frequency"
                             else ["--base217-budget-screen", str(predictions)])
                    live(args)
                    result = json.loads(dest.read_bytes())
                    case[policy] = result.get("next_request")
                trials[name].append(case)

    # Only open archived measurements after fixing every policy's first choice.
    sweep = {(r["program"], r["formula"]): r for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    candidate_by_id = {c.identity: c for c in archive.public_inventory()}
    lookup, options = {}, {}
    for name, cases in trials.items():
        for case in cases:
            for policy in POLICIES:
                request = case[policy]
                if request is None:
                    continue
                key = request["candidate_id"]
                info = options.setdefault(key, {"program": name, "formula": request["formula"],
                                                "estimated_cycles_saved": request["estimated_cycles_saved"]})
                if request["integrated_lut4_estimate"] is not None:
                    info["integrated_lut4_estimate"] = request["integrated_lut4_estimate"]
                for field in ("replacement_kind", "implementation_id", "candidate_firmware_sha256"):
                    if field in request:
                        info[field] = request[field]
                case[policy] = key
                # A different physical implementation of identical semantics cannot borrow a published route.
                if "implementation_id" in request:
                    info["measured"] = None
                else:
                    pair = (name, request["formula"])
                    if pair not in lookup:
                        candidate = candidate_by_id[key]
                        o = archive.open_build(candidate, sweep[pair], stock)
                        lookup[pair] = {k: o[k] for k in ("build", "verified", "lut_delta", "cycles", "fmax_mhz", "speedup")}
                    info["measured"] = lookup[pair]
    return dict(builds_run=0, stock_configuration=archive.CONFIG, proof_sha256=pins,
                frozen_predictions_sha256=archive.digest(predictions.read_bytes()), trials=trials, requests=options)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sites", type=Path, required=True)
    print(json.dumps(replay(parser.parse_args().sites), indent=2, allow_nan=False))
