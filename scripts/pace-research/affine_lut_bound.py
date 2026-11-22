"""Construct a single-level isolated LUT4 bound for exact RV32 affine outputs."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula
import replay_hardware_shortlist as archive
import replay_cycle_selection as replay

WIDTH = 32
ONE = 1 << (2 * WIDTH)
LEAVES = ONE - 1


class Unknown(ValueError):
    """The guarded affine rules do not prove the requested formula."""


def constant_word(value):
    return tuple(ONE if value & (1 << bit) else 0 for bit in range(WIDTH))


def bitwise(op, left, right):
    if op == "xor":
        return tuple(x ^ y for x, y in zip(left, right))
    result = []
    for x, y in zip(left, right):
        if x == y:
            result.append(x)
        elif x ^ y == ONE:
            result.append(0 if op == "and" else ONE)
        elif op == "and" and 0 in (x, y):
            result.append(0)
        elif op == "or" and ONE in (x, y):
            result.append(ONE)
        elif x in (0, ONE):
            result.append(y)
        elif y in (0, ONE):
            result.append(x)
        else:
            raise Unknown(f"unproved nonlinear {op}")
    return tuple(result)


def affine_bits(node):
    if not node.children:
        if isinstance(node.value, int):
            return constant_word(node.value)
        origin = ("in0", "in1").index(node.value) * WIDTH
        return tuple(1 << (origin + bit) for bit in range(WIDTH))

    op = node.value
    if op == "lui":
        return affine_bits(node.children[0])
    if op not in {"xor", "xori", "and", "andi", "or", "ori", "add", "addi",
                  "sll", "slli", "srl", "srli", "sra", "srai"}:
        raise Unknown(f"unsupported operator {op}")
    left, right = map(affine_bits, node.children)
    if op in {"xor", "xori", "and", "andi", "or", "ori"}:
        return bitwise(op.removesuffix("i"), left, right)
    if op in {"add", "addi"}:
        if all(row in (0, ONE) for row in left + right):
            value = sum(1 << bit for word in (left, right) for bit, row in enumerate(word) if row)
            return constant_word(value)
        if any(x and y for x, y in zip(left, right)):
            raise Unknown("unproved carry in add")
        return tuple(x | y for x, y in zip(left, right))
    if any(row not in (0, ONE) for row in right[:5]):
        raise Unknown("register-dependent shift amount")
    distance = sum(1 << bit for bit, row in enumerate(right[:5]) if row)
    if op in {"sll", "slli"}:
        return (0,) * distance + left[:WIDTH - distance]
    fill = left[-1] if op in {"sra", "srai"} else 0
    return left[distance:] + (fill,) * distance


def bound(formula):
    try:
        outputs = affine_bits(parse_formula(formula))
    except Unknown as error:
        return {"lut4_bound": None, "abstention": str(error)}
    fanin = tuple((row & LEAVES).bit_count() for row in outputs)
    if max(fanin) > 4:
        return {"lut4_bound": None, "abstention": "output support exceeds four", "max_fanin": max(fanin)}
    # Identity bits and constants only need wires. Count opposite polarity
    # truth functions separately, even when a mapper might absorb an inversion.
    nontrivial = {row for row, size in zip(outputs, fanin)
                  if size >= 2 or size == 1 and row & ONE}
    return {"lut4_bound": len(nontrivial), "max_fanin": max(fanin),
            "output_support_histogram": dict(sorted(Counter(fanin).items())),
            "distinct_functions_including_constants_and_wires": len(set(outputs))}


def output_support(formula):
    """Expose a checkable list of the exact signed parity terms per output."""
    return [
        {"output_bit": bit, "constant": int(bool(row & ONE)),
         "support": [f"in{leaf // WIDTH}[{leaf % WIDTH}]"
                     for leaf in range(2 * WIDTH) if row & (1 << leaf)]}
        for bit, row in enumerate(affine_bits(parse_formula(formula)))
    ]


def evaluate_affine(outputs, in0, in1):
    values = ONE | in0 | (in1 << WIDTH)
    return sum(((row & values).bit_count() % 2) << bit for bit, row in enumerate(outputs))


def self_test():
    supported = {
        "xor(in0,in1)": 32, "xor(in0,xor(in0,in1))": 0,
        "add(srli(in0,6),slli(in0,26))": 0,
        "or(srli(in0,6),slli(in0,26))": 0,
        "xori(srai(in0,31),-1)": 1,
        "or(xor(in0,in1),xori(xor(in0,in1),-1))": 0,
        "and(xor(in0,in1),xori(xor(in0,in1),-1))": 0,
        "srl(in0,ori(andi(in1,-32),3))": 0,
        "addi(lui(-2147483648),-1)": 0,
        "xor(srai(in0,15),srai(in1,15))": 17,
    }
    declined = {
        "mul(in0,in1)": "unsupported operator mul",
        "add(in0,in1)": "unproved carry in add",
        "and(in0,in1)": "unproved nonlinear and",
        "or(in0,in1)": "unproved nonlinear or",
        "srl(in0,in1)": "register-dependent shift amount",
        "xor(xor(xor(xor(in0,in1),srli(in0,1)),srli(in1,1)),srli(in1,2))": "output support exceeds four",
    }
    rng = Random(141)
    values = [(0, 0), (0xFFFFFFFF, 0), (0xAAAAAAAA, 0x55555555)]
    values.extend((1 << bit, 0) for bit in range(WIDTH))
    values.extend((0, 1 << bit) for bit in range(WIDTH))
    values.extend((rng.getrandbits(WIDTH), rng.getrandbits(WIDTH)) for _ in range(256))
    for formula, expected in supported.items():
        assert bound(formula)["lut4_bound"] == expected, formula
        node = parse_formula(formula)
        outputs = affine_bits(node)
        assert all(evaluate_affine(outputs, x, y) == evaluate_formula(node, x, y)
                   for x, y in values), formula
    assert all(bound(formula)["abstention"] == reason for formula, reason in declined.items())
    return {"supported_controls": len(supported), "abstention_controls": len(declined),
            "software_values_per_supported_formula": len(values)}


def errors(rows):
    result = {"rows": len(rows)}
    for kind in ("original", "shadow"):
        if rows:
            residual = [row[kind] - row["measured"] for row in rows]
            result[kind] = {"mae": sum(map(abs, residual)) / len(rows),
                            "underestimates": sum(delta < 0 for delta in residual),
                            "maximum_underestimate": max(0, -min(residual))}
    return result


def isolated_audit(points, analyze):
    records = []
    for row in archive.historic("dataset"):
        formula = row["formula"]
        identity = row["candidate_id"]
        proof = analyze(formula)
        upper = proof["lut4_bound"]
        point = points[identity]
        records.append({"program": row["benchmark"], "formula": formula,
                        "candidate_id": identity, "measured": int(row["lut4_count"]),
                        "original": point, "shadow": point if upper is None else upper,
                        "analysis": proof})
    covered = [row for row in records if row["analysis"]["lut4_bound"] is not None]
    over_bound = [row for row in covered if row["measured"] > row["shadow"]]
    return {
        "all": errors(records), "covered": errors(covered), "covered_unique_formulas": len({
            row["formula"] for row in covered}),
        "abstentions": dict(Counter(row["analysis"]["abstention"] for row in records
                                    if row["analysis"]["lut4_bound"] is None)),
        "mapped_exceeds_constructive_bound": len(over_bound),
        "largest_mapping_excess_cases": sorted(
            over_bound, key=lambda row: (row["shadow"] - row["measured"], row["formula"])
        )[:10],
        "records": records,
    }


def decision_replay(points, analyze):
    inventory = archive.public_inventory()
    pools = archive.shortlist(inventory)
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    lookup = {(row["program"], row["formula"]): row for row in sweep}
    stock = {row["benchmark"]: row for row in archive.rows(ROOT / "hw/results/baseline.csv")}
    labels = replay.isolated_training_labels()
    saved = json.loads((ROOT / "results/pace-cycle-selection/decisions.json").read_text())
    originals = {(entry["program"], entry["cap"], entry["allowance"]): entry
                 for entry in saved["decisions"] if entry["policy"] == "integrated_cycle"}
    shadow, counts = [], Counter()
    point_rows = []
    for program, pool in pools.items():
        excluded = {candidate.formula for candidate in inventory if candidate.program == program}
        offset, _ = replay.overhead_fold(program, excluded, sweep, labels)
        modified = dict(points)
        for candidate in pool:
            proof = analyze(candidate.formula)
            isolated = proof["lut4_bound"]
            if isolated is not None:
                modified[candidate.identity] = isolated
            point_rows.append({"program": program, "formula": candidate.formula,
                               "candidate_id": candidate.identity, "median_offset": offset,
                               "bound": isolated,
                               "original_isolated": points.get(candidate.identity),
                               "shadow_isolated": modified.get(candidate.identity)})
        old_pool = replay.corrected(pool, points, offset)
        new_pool = replay.corrected(pool, modified, offset)

        def outcome(candidate):
            return archive.open_build(candidate, lookup[candidate.program, candidate.formula], stock)

        for cap in archive.CAPS:
            for allowance in (1, 3):
                old = archive.trial(old_pool, "integrated_cycle", cap, allowance, outcome)
                expected = originals[program, cap, allowance]
                assert all(expected[key] == value for key, value in old.items())
                new = archive.trial(new_pool, "integrated_cycle", cap, allowance, outcome)
                change = "improved" if new["speedup"] > old["speedup"] else (
                    "worse" if new["speedup"] < old["speedup"] else "tie")
                order_changed = old["attempted"] != new["attempted"]
                counts[change] += 1
                counts["order_changes"] += order_changed
                shadow.append({"program": program, "cap": cap, "allowance": allowance,
                               "classification": change, "order_changed": order_changed,
                               "original": old, "shadow": new})
    measured = {(row["program"], row["formula"]): int(row["lut_delta"]) for row in sweep}
    screens = {}
    for cap in archive.CAPS:
        screen = {}
        for kind in ("original", "shadow"):
            pair = [(row[f"{kind}_isolated"] + row["median_offset"],
                     measured[row["program"], row["formula"]])
                    for row in point_rows
                    if row[f"{kind}_isolated"] is not None and row["median_offset"] is not None]
            screen[kind] = {"known_rows": len(pair),
                            "false_accepts": sum(predicted <= cap < actual for predicted, actual in pair),
                            "false_rejects": sum(actual <= cap < predicted for predicted, actual in pair)}
        screens[cap] = screen
    return {"summary": {key: counts[key] for key in ("improved", "worse", "tie", "order_changes")},
            "integrated_area_point_screen": screens, "decisions": shadow, "points": point_rows}


def run():
    controls = self_test()
    path = ROOT / "results/cpu-node-pace/affine-area/protocol.json"
    memo = {}
    def analyze(formula):
        if formula not in memo:
            memo[formula] = bound(formula)
        return memo[formula]

    sigma = json.loads((ROOT / "results/selection-iterations/sha256/sigma.json").read_text())
    formulas = {"fragment": sigma["archived_reference"]["fragment_formula"],
                "sum1": sigma["families"]["S1"]["formula"]}
    pair = {name: {"formula": formula, **analyze(formula), "outputs": output_support(formula)}
            for name, formula in formulas.items()}
    points = replay.model_points()
    isolated = isolated_audit(points, analyze)
    for item in pair.values():
        item["october_isolated_mapped_labels"] = sorted({
            row["measured"] for row in isolated["records"] if row["formula"] == item["formula"]
        })
    return {
        "schema": "isaforge-affine-area-shadow-receipt-v1",
        "protocol_sha256": sha256(path.read_bytes()).hexdigest(),
        "controls": controls, "sha_pair": pair,
        "isolated_audit": isolated,
        "archive_replay": decision_replay(points, analyze),
        "new_mapping": 0, "new_builds": 0, "new_fits": 0, "new_labels": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--formula", help="Explain or abstain on a single formula")
    action.add_argument("--self-test", action="store_true")
    action.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.formula:
        payload = bound(args.formula)
        if payload["lut4_bound"] is not None:
            payload["outputs"] = output_support(args.formula)
    elif args.self_test:
        payload = self_test()
    else:
        payload = run()
    print(json.dumps(payload, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
