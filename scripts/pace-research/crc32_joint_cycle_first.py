"""Replay the optimized CRC32 prebuild choice from stock placements and frozen points."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as selection
from hw.engine.cycle_cost import instruction_cycles
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula

ARCHIVE = selection.archive
SOFTWARE = ROOT / "results/cpu-node-pace/software"
CRC32 = SOFTWARE.parent
PROGRAM = "crc32"
CAPS = (100, 250, 500, 750)
ALLOWANCES = (1, 3)
RANK_INPUTS = ("formula", "candidate_id", "stock_executions", "retired_saved", "modeled_cycles_saved",
               "isolated_point", "integrated_point")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return ARCHIVE.digest(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prebuild_rows(pool):
    """Keep only policy inputs when a caller supplies a candidate table."""
    rows = [{key: row[key] for key in RANK_INPUTS} for row in pool]
    identities = {r["candidate_id"] for r in rows}
    require(len(identities) == len({r["formula"] for r in rows}) == len(rows)
            and all(type(r[key]) is int for r in rows
                    for key in ("stock_executions", "retired_saved", "modeled_cycles_saved"))
            and all(isinstance(r["formula"], str) and isinstance(r["candidate_id"], str)
                    and r["stock_executions"] > 0 and r["retired_saved"] >= 0 for r in rows)
            and all(type(r[k]) in (int, float) and math.isfinite(r[k]) and r[k] >= 0
                    for r in rows for k in ("isolated_point", "integrated_point")), "Invalid eligible pool")
    return rows


def rank(pool):
    rows = prebuild_rows(pool)
    frequency = sorted(rows, key=lambda r: (-r["retired_saved"], r["formula"]))
    decisions = []
    for cap in CAPS:
        cycles = sorted(rows, key=lambda r: (max(0, r["integrated_point"] - cap),
                                            -r["modeled_cycles_saved"], -r["retired_saved"], r["formula"]))
        for n in ALLOWANCES:
            decisions.append(dict(cap=cap, allowance=n,
                                  A_frequency=[r["candidate_id"] for r in frequency[:n]],
                                  B_area_then_cycles=[r["candidate_id"] for r in cycles[:n]]))
    return decisions


def cache_points(receipt, rows, work):
    requests = [{"benchmark": PROGRAM, "candidate_id": r["candidate_id"], "formula": r["formula"]} for r in rows]
    inventory = [
        ARCHIVE.Candidate(PROGRAM, r["formula"], r["candidate_id"], i, 0, 0, None)
        for i, r in enumerate(rows, 1)
    ]
    request = work / "request.json"
    model = work / "model.json"
    request.write_text(json.dumps(requests))
    model.write_text(json.dumps(receipt))
    return selection.mixed_base_points(model, request, PROGRAM, inventory, ())[:2]


def stock_pool():
    files = {
        "joint_stock": SOFTWARE / "crc32-joint.json",
        "joint_placement": SOFTWARE / "crc32-joint-placement.json",
        "joint_model": SOFTWARE / "crc32-joint-model.json",
        "static_proof_receipt": SOFTWARE / "crc32-invariant-multiply.json",
        "original_placement": CRC32 / "retained-crc32-rank.json",
        "original_mixed": CRC32 / "retained-crc32-mixed-rank.json",
        "fit_formulas": ROOT / "results/feature-comparison/rows.json",
        "fit_metadata": ROOT / "models/base/model.json",
    }
    joint, placement, proof_receipt = (read(files[name]) for name in ("joint_stock", "joint_placement", "static_proof_receipt"))
    proof = proof_receipt["proof"]
    formula = proof_receipt["formula"]
    stock = joint["measurements"]["joint"]
    require(joint["program"] == PROGRAM and proof_receipt["joint_baseline_receipt_sha256"] == digest(files["joint_stock"])
            and stock["flat_sha256"] == proof_receipt["stock_flat_sha256"] == placement["stock_flat_sha256"]
            and stock["stock_exit_word"] == 1 and stock["matches_reference_stream"],
            "Stock and static site proof do not identify the same verified image")
    node = parse_formula(formula)
    word = int(proof_receipt["stock_instruction"], 16)
    require(node.value == "mul" and node.children[0].value == "in0" and node.children[1].value == "addi"
            and evaluate_formula(formula, 1, 0) == proof["constant"]
            and word & 0xfe00707f == 0x02000033 and (word >> 7) & 31 == proof["rd"]
            and {(word >> 15) & 31, (word >> 20) & 31} == {proof["variable_reg"], proof["constant_reg"]}
            and proof["header"] <= proof["multiply_pc"] < proof["backedge"]
            and all(proof["entry"] <= pc < proof["header"] for pc in proof["constant_writers"]),
            "Unexpected stock site or static constant proof")
    mul_pc = hex(proof["multiply_pc"])
    mul_runs = stock["multiply_pc_counts"][mul_pc]
    special_id = ARCHIVE.candidate_id(PROGRAM, formula)
    original = read(files["original_placement"])
    with TemporaryDirectory(prefix="isaforge-crc32-cycle-first-") as temp:
        work = Path(temp)
        points, origins = cache_points(read(files["joint_model"]), placement["candidates"], work)
        old, old_origins = cache_points(read(files["original_mixed"])["point_provenance"], original["placements"], work)
    points[special_id], origins[special_id] = old[special_id], old_origins[special_id]

    # Reuse the existing additive calibration with both current and original inventories excluded.
    excluded = {r["formula"] for r in (*placement["candidates"], *original["placements"])}
    offset, support = selection.overhead_fold(PROGRAM, excluded, ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv"),
                                             selection.isolated_training_labels())
    require(offset == placement["calibration_offset_lut4"] and
            [item["build"] for item in support] == placement["calibration_cores"], "Held-out calibration differs")

    def candidate(formula, identity, runs, retired, cycles, kind):
        require(origins[identity]["descriptor_source"] == "release_exact_cache", "Candidate lacks a release point")
        return dict(formula=formula, candidate_id=identity, stock_executions=runs, retired_saved=retired,
                    modeled_cycles_saved=cycles, isolated_point=points[identity],
                    integrated_point=max(0, points[identity] + offset), placement=kind)

    pool = []
    for row in placement["candidates"]:
        if not row["sites"]:
            require(row["placed_saved"] == 0, "Unplaced candidate has nonzero savings")
            continue
        runs = sum(site["runs"] for site in row["sites"])
        require(row["placed_saved"] == runs * (row["size"] - 1), "Fusion stock counters disagree")
        cycles = selection.estimated_cycles_saved(row["formula"], row["size"], row["placed_saved"])
        require(cycles == row["estimated_cycles_saved"], "Archived prebuild cycle estimate differs")
        pool.append(candidate(row["formula"], row["candidate_id"], runs, row["placed_saved"], cycles, "finder fusion"))
    mul_cost, custom_cost = instruction_cycles(node), 5
    pool.append(candidate(formula, special_id, mul_runs, 0,
                          mul_runs * (mul_cost - custom_cost), "one stock multiply to one custom instruction"))
    require(len(pool) == 10 and selection.singleton_id(formula) == proof_receipt["core"], "Changed CRC32 candidate pool")
    fitted = read(files["fit_formulas"])
    fit_indices = read(files["fit_metadata"])["training_provenance"]["fit_indices"]
    require([r["development_index"] for r in fitted] == fit_indices, "Unexpected base217 fitting records")
    for row in pool:
        row["fit_formula_indices"] = [r["development_index"] for r in fitted if r["formula"] == row["formula"]]
        row["descriptor_sha256"] = origins[row["candidate_id"]]["descriptor_sha256"]
    return dict(
        program=PROGRAM, configuration=ARCHIVE.CONFIG, eligible_pool=pool,
        inputs_sha256={str(path.relative_to(ROOT)): digest(path) for path in files.values()},
        offset_lut4=offset, offset_calibration_core_count=len(support),
        policy_order={"A_frequency": ["descending retired savings", "formula"],
                      "B_area_then_cycles": ["ascending predicted LUT4 overshoot", "descending modeled cycle savings",
                                             "descending retired savings", "formula"]},
        invariant_multiply=dict(stock_pc=mul_pc, stock_instruction_cycles=mul_cost, custom_instruction_cycles=custom_cost,
                                historical_core=selection.singleton_id(formula)),
        scope="Post hoc prebuild replay on one optimized CRC32 workload. The invariant candidate was designed with "
              "prior exposure to stock CRC32 and an existing historical routed core. Cache and fit exposure are recorded; "
              "the additive offset excludes CRC32 and the original and current candidate formulas. Ranking uses stock "
              "PC counts, static proof, modeled cycle charges, and frozen isolated predictions. No candidate execution "
              "outcomes or target hardware labels contribute to either ranking. No head-to-head hardware endpoint is verified.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pool", type=Path, help="Optional JSON array of already eligible prebuild rows with area points")
    args = parser.parse_args()
    payload = {"eligible_pool": prebuild_rows(read(args.pool))} if args.pool else stock_pool()
    payload["decisions"] = rank(payload["eligible_pool"])
    print(json.dumps(payload, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
