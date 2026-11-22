"""Recover the normal compiler placements on the stock four-column typed firmware."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from crc32_software_baseline import FLAGS, find_placements, require, sha

NAME = "matmult-int"
RESULTS = Path(__file__).resolve().parents[2] / "results/cpu-node-pace"


def prepare(firmware, cross, embench, out):
    results = json.loads((RESULTS / "software/matmult-four-column-typed.json").read_bytes())
    proof = results["generic_signed16_proof"]
    elf, flat, pcs = (firmware / f"pico.{ext}" for ext in ("elf", "bin", "pcs"))
    require(proof["program"] == NAME and results["full_generic_site_coverage"]
            and sha(elf.read_bytes()) == results["pico_elf_sha256"] == proof["stock_elf_sha256"]
            and sha(flat.read_bytes()) == results["pico_flat_sha256"] == proof["stock_flat_sha256"]
            and sha(pcs.read_bytes()) == proof["timed_pcs_sha256"], "Typed firmware or stock proof disagrees")
    assembly = [firmware / name for name in ("embench-hooks.s", "main.s", "beebsc.s", "matmult-int.s")]
    with TemporaryDirectory() as temp:
        inventory, placements, _, _ = find_placements(
            NAME, Path(temp), str(cross / "riscv-none-elf-"), [*FLAGS, "-I", str(embench / "support")],
            assembly, elf, flat.read_bytes(), pcs, results["stock_after"]["instret"])
    out.mkdir(exist_ok=False)
    (out / "sites.json").write_text(json.dumps(proof, indent=2) + "\n")
    (out / "placements.json").write_text(json.dumps(placements, indent=2) + "\n")
    fields = ("program", "formula", "rank", "size", "placeable_sites_executed", "placeable_saved",
              "retained_input_root", "stock_flat_sha256", "timed_pcs_sha256")
    with (out / "placement.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        for c in inventory:
            writer.writerow((NAME, c.formula, c.finder_rank, c.size, c.executed_sites, c.saved, True,
                             proof["stock_flat_sha256"], proof["timed_pcs_sha256"]))
    return dict(formulas=len(inventory), eligible=sum(c.executed_sites > 0 for c in inventory),
                placed_sites=sum(c.executed_sites for c in inventory), stock_cycles=results["stock_after"]["window_cycles"])


def rank(placement):
    """Use the qualified ordinary inventory and the compiler's signed-16 certificate."""
    sys.path.insert(0, str(RESULTS.parents[1] / "scripts"))
    from replay_selection_headroom import main as select
    typed = json.loads((RESULTS / "software/matmult-four-column-typed.json").read_bytes())
    proof = typed["generic_signed16_proof"]
    predictions = RESULTS / "build-acquisition/base-predictions.json"
    grid = []
    with TemporaryDirectory() as tmp:
        sites = Path(tmp) / "sites.json"
        sites.write_text(json.dumps(proof, indent=2) + "\n")
        for cap in (100, 250, 500, 750):
            case = {"cap": cap, "allowance": 1}
            for policy in ("ordinary", "frequency", "cycle_first"):
                output = Path(tmp) / f"{policy}-{cap}.json"
                args = ["rank-next", "--program", NAME, "--stock-cycles", str(typed["stock_after"]["window_cycles"]),
                        "--placement", str(placement), "--builds", "1", "--cap", str(cap), "--output", str(output)]
                if policy != "ordinary":
                    args.extend(["--signed16-sites", str(sites)])
                args += ["--placement-frequency"] if policy == "frequency" else ["--base217-budget-screen", str(predictions)]
                select(args)
                data = json.loads(output.read_bytes())
                case[policy] = dict(action=data["status"], request=data.get("next_request"),
                                    best_verified=data["observed_best_speedup"])
                if policy == "cycle_first":
                    case[policy]["estimated_integrated_lut4"] = data["signed16_serial"]["integrated_lut4_estimate"]
                    case[policy]["predicted_over_cap"] = data["predicted_over_cap"]
            grid.append(case)
    return dict(workload="typed four-column matmult-int", physical_builds=0,
                placement_sha256=sha(placement.read_bytes()), stock_flat_sha256=proof["stock_flat_sha256"],
                frozen_base_predictions_sha256=sha(predictions.read_bytes()), cases=grid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    build = modes.add_parser("prepare", help="Relink marked assembly and recover actual ordinary placements")
    for arg in ("firmware", "cross", "embench", "out"):
        build.add_argument("--" + arg, type=lambda v: Path(v).resolve(), required=True)
    choose = modes.add_parser("rank", help="Replay first requests from matched placement data")
    choose.add_argument("--placement", type=Path, required=True)
    args = vars(parser.parse_args())
    fn = prepare if args.pop("mode") == "prepare" else rank
    print(json.dumps(fn(**args), indent=2))
