"""Replay both declared iterations. Rank a new program with pre-build inputs only."""

import argparse
import csv
import io
import json
import math
import re
import subprocess
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from statistics import median

import replay_hardware_shortlist as archive
from constant_multiply_probe import ProbeCache, screen

from hw.engine.cycle_cost import (
    depends_on_input,
    estimated_cycles_saved,
    operations,
    reconciled_shift_placement,
    shift_steps,
)
from hw.isaforge.features import parse_formula
from hw.engine.stock_rv32 import formula_for_constant

OUT = archive.ROOT / "results/pace-cycle-selection"
MODEL_REV = "b64716a2b94b332fdbced677869620bb949c073d"
MODEL = "results/2026-10-13-prospective/models/development-evaluation.json"
POLICIES = ("frequency", "area_merit", "cycle_tiebreak", "integrated_cycle")
PROFILE_POLICY = "integrated_cycle_stock_profile"
PROFILE_SCHEMA = "isaforge.stock_cycle_profile.v1"
PROFILE_SOURCE_SCHEMA = "isaforge.stock_cycle_profile_source.v1"
PROFILE_INPUTS = ("candidates_sha256", "stock_image_sha256", "stock_trace_sha256")
MIXED_BASE_POLICY = "base217_mixed_shadow"
MIXED_BASE_SCHEMA = "isaforge-exact-source-mixed-diagnostic-v1"
PORTABLE_INFERENCE = archive.ROOT / "results/cpu-node-pace/portable-inference"
# Same base metadata pin as scripts/predict.py. Ranking never imports or loads the model.
BASE_SCHEMA_SHA256 = "42d21cd093ed9b863668fcc01d12ed4d09ebb1590e0bdffb408fdf66d5f74676"


def model_points():
    report = json.loads(subprocess.check_output(["git", "show", f"{MODEL_REV}:{MODEL}"], cwd=archive.ROOT))
    assert report["method"] == "exploratory benchmark holdout with identical-formula exclusion"
    points = {}
    for fold in report["folds"]:
        p = fold["held_out_benchmark"]
        for r in fold["predictions"]["resource_ridge"]:
            identity = archive.candidate_id(p, r["formula"])
            assert r["candidate_id"] == identity and r["benchmark"] == p and identity not in points
            assert r["model"] == "resource_ridge" and r["target"] == report["target"]
            value = float(r["predicted_lut4"])
            assert math.isfinite(value) and value >= 0
            points[identity] = value
    assert len(points) == report["training_row_count"]
    return points


def singleton_id(formula):
    return archive.digest(json.dumps([formula]).encode())[:12]


def overhead_fold(program, excluded, sweep, isolated):
    """Exclude target identities before reading any integrated label. Return one pair per core."""
    forbidden_builds = {singleton_id(f) for f in excluded}
    pairs = {}
    for r in sweep:
        f = r["formula"]
        core = Path(r["build"]).name
        if r["program"] == program or f in excluded or core in forbidden_builds:
            continue
        if f not in isolated or r["status"] != "ok":
            continue
        assert core == singleton_id(f)
        if any(r[k] != "True" for k in ("verified", "micro_ok", "stock_unchanged")):
            continue
        delta = int(r["lut_delta"])
        pair = {
            "build": core,
            "formula": f,
            "integrated_lut4_delta": delta,
            "isolated_measured_lut4": isolated[f],
        }
        if core in pairs and pair != pairs[core]:
            raise ValueError("Conflicting calibration labels for the same build")
        pairs[core] = pair
    offset = (
        median(r["integrated_lut4_delta"] - r["isolated_measured_lut4"] for r in pairs.values())
        if pairs
        else None
    )
    return offset, list(pairs.values())


def isolated_training_labels():
    return {r["formula"]: int(r["ice40_lut4_count"]) for r in archive.historic("synthesis-metrics")}


def corrected(pool, points, offset):
    return [
        replace(
            c,
            integrated_prediction=max(0, points[c.identity] + offset)
            if offset is not None and c.identity in points
            else None,
        )
        for c in pool
    ]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n")


def replay(dest):
    inventory = archive.public_inventory()
    pools = archive.shortlist(inventory)
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    lookup = {(r["program"], r["formula"]): r for r in sweep}
    base = {r["benchmark"]: r for r in archive.rows(archive.ROOT / "hw/results/baseline.csv")}
    points = model_points()
    known = {c.identity for c in inventory if c.isolated_prediction is not None}
    assert points.keys() == known
    isolated = isolated_training_labels()
    folds, scores, decisions = {}, [], []
    for p, pool in pools.items():
        excluded = {c.formula for c in inventory if c.program == p}
        offset, support = overhead_fold(p, excluded, sweep, isolated)
        folds[p] = {
            "median_offset": offset,
            "training_cores": support,
            "excluded_program": p,
            "excluded_inventory_formulas": len(excluded),
        }
        pool = corrected(pool, points, offset)

        def measure(c):
            return archive.open_build(c, lookup[c.program, c.formula], base)

        trials = [
            dict(program=p, cap=cap, allowance=n, **archive.trial(pool, policy, cap, n, measure))
            for cap in archive.CAPS
            for n in (1, 3)
            for policy in POLICIES
        ]
        outcomes = [measure(c) for c in pool]
        for c, o in zip(pool, outcomes):
            scores.append(
                {
                    "program": p,
                    "formula": c.formula,
                    "candidate_id": c.identity,
                    "build": o["build"],
                    "size": c.size,
                    "placeable_saved": c.saved,
                    "executed_sites": c.executed_sites,
                    "estimated_cycles_saved": estimated_cycles_saved(c.formula, c.size, c.saved),
                    "actual_cycles_saved": o["baseline_cycles"] - o["cycles"] if o["verified"] else None,
                    "original_isolated_point": c.isolated_prediction,
                    "resource_isolated_point": points.get(c.identity),
                    "integrated_point": c.integrated_prediction,
                    "measured_delta": o.get("lut_delta"),
                }
            )
        for t in trials:
            oracle = archive.best(outcomes, t["cap"])
            t["oracle_speedup"] = oracle["speedup"] if oracle else 1.0
            t["gap"] = round(t["oracle_speedup"] - t["speedup"], 4)
            decisions.append(t)
    dest.mkdir(parents=True, exist_ok=True)
    write_json(dest / "folds.json", folds)
    write_json(dest / "points.json", scores)
    write_json(dest / "decisions.json", {"configuration": archive.CONFIG, "decisions": decisions})


def replay_screen(dest, probe):
    inventory = archive.public_inventory()
    points = model_points()
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    lookup = {(r["program"], r["formula"]): r for r in sweep}
    base = {r["benchmark"]: r for r in archive.rows(archive.ROOT / "hw/results/baseline.csv")}
    isolated = isolated_training_labels()
    decisions = []

    def measure(c):
        return archive.open_build(c, lookup[c.program, c.formula], base)

    for program, pool in archive.shortlist(inventory).items():
        offset, _ = overhead_fold(
            program, {c.formula for c in inventory if c.program == program}, sweep, isolated
        )
        public = corrected(pool, points, offset)
        for cap in archive.CAPS:
            for builds in (1, 3):
                screened, receipts = screen(public, cap, builds, offset, probe)
                before = archive.trial(public, "integrated_cycle", cap, builds, measure)
                after = archive.trial(screened, "integrated_cycle", cap, builds, measure)
                after["policy"] = "targeted_mapping"
                decisions.append(
                    {
                        "program": program,
                        "cap": cap,
                        "build_allowance": builds,
                        "median_overhead": offset,
                        "probes": {
                            f: {k: r.get(k) for k in ("status", "isolated_lut4", "elapsed_seconds")}
                            for f, r in receipts.items()
                        },
                        "before": before,
                        "after": after,
                    }
                )
    write_json(dest, {"configuration": archive.CONFIG, "decisions": decisions})


def public_points(path, program, pool):
    result = {}
    for r in json.loads(path.read_text()):
        if r["benchmark"] != program:
            continue
        k = archive.candidate_id(program, r["formula"])
        value = r["predicted_lut4"]
        if (
            k != r["candidate_id"]
            or k in result
            or r["target"] != "isolated iCE40 mapped SB_LUT4 count"
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"Invalid prediction for {k}")
        result[k] = value
    if result.keys() - {c.identity for c in pool}:
        raise ValueError("Foreign candidate in program predictions")
    return result


def base_shadow_points(path, program, inventory, *, allow_empty_program=False):
    """Read the isolated point estimates emitted by scripts/predict.py --model base."""
    payload = path.read_bytes()
    receipt = json.loads(payload)
    if not isinstance(receipt, dict) or (
        receipt.get("model"), receipt.get("fits"), receipt.get("calibration_status")
    ) != ("base", 0, "uncalibrated"):
        raise ValueError("Expected the frozen base inference receipt")
    rows = receipt.get("predictions")
    if not isinstance(rows, list) or type(receipt.get("candidate_count")) is not int or len(rows) != receipt["candidate_count"]:
        raise ValueError("Incomplete inference receipt")
    identities = {c.identity for c in inventory}
    points = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("benchmark"), str):
            raise ValueError("Expected a program prediction in the frozen base inference receipt")
        if row["benchmark"] != program:
            continue
        if not isinstance(row.get("formula"), str):
            raise ValueError(f"Missing prediction formula for {program}")
        identity = archive.candidate_id(program, row["formula"])
        value = row.get("predicted_lut4")
        if (
            identity != row.get("candidate_id") or identity not in identities or identity in points
            or row.get("model") != "mapping_v6" or row.get("calibration_status") != "uncalibrated"
            or type(value) not in (int, float) or not math.isfinite(value) or value < 0
        ):
            raise ValueError(f"Invalid base prediction for {identity}")
        points[identity] = value
    if rows and not points and not allow_empty_program:
        raise ValueError(f"No base predictions for {program}")
    return points, archive.digest(payload)


def strict_json(path, kind, context):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate {context} key {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"Invalid {context} JSON constant {value}")

    payload = path.read_bytes()
    data = json.loads(payload, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if not isinstance(data, kind):
        raise ValueError(f"Invalid {context} JSON type in {path}")
    return data, archive.digest(payload)


def profile_json(path):
    return strict_json(path, dict, "stock profile")


def mixed_base_pins():
    root = PORTABLE_INFERENCE / "exact-source"
    protocol = json.loads((root / "sha-extended-protocol.json").read_text())
    build, build_sha = strict_json(root / "build.json", dict, "Linux build receipt")
    cache, cache_sha = strict_json(PORTABLE_INFERENCE / "exact-cache.json", dict, "release cache receipt")
    model, model_sha = strict_json(archive.ROOT / "models/base/model.json", dict, "base model metadata")
    if (build_sha != protocol["linux_build_receipt_sha256"]
            or cache_sha != protocol["archive"]["exact_cache_receipt_sha256"]
            or model_sha != BASE_SCHEMA_SHA256):
        raise ValueError("Local mixed Base217 provenance differs from its frozen pins")
    return {
        "source_build_receipt_sha256": build_sha,
        "model": {"name": "base", "artifact_sha256": model["artifact_sha256"], "schema_sha256": model_sha},
        "release_tool": build["deployed_model_tool"],
        "independent_linux_tool": build["pin"]["frozen_tool"],
        "frozen_cache_source_sha256": cache["cache_sources_sha256"],
    }, model["feature_columns"]


def release_descriptor_hashes(source_pins, columns, formulas):
    """Resolve only requested release vectors from the authenticated cache files."""
    hashes = {}
    for ref, sha in source_pins.items():
        payload = subprocess.check_output(["git", "show", ref], cwd=archive.ROOT, timeout=30)
        if archive.digest(payload) != sha:
            raise ValueError(f"Frozen descriptor cache source differs: {ref}")
        document = json.loads(payload)
        if document["columns"] != columns:
            raise ValueError(f"Frozen descriptor cache feature order differs: {ref}")
        for row in document["records"]:
            formula = row["formula"]
            if formula not in formulas:
                continue
            # The producer serializes a float64 array with compact separators.
            encoded = json.dumps([float(value) for value in row["values"]],
                                 separators=(",", ":"), allow_nan=False).encode()
            descriptor_sha = archive.digest(encoded)
            if hashes.setdefault(formula, descriptor_sha) != descriptor_sha:
                raise ValueError(f"Conflicting frozen descriptor for {formula}")
    return hashes


def mixed_base_points(path, request_path, program, inventory, pool):
    receipt, fingerprint = strict_json(path, dict, "mixed Base217 receipt")
    requests, request_sha = strict_json(request_path, list, "mixed Base217 request")
    pins, columns = mixed_base_pins()
    if (receipt.get("schema") != MIXED_BASE_SCHEMA or receipt.get("request_sha256") != request_sha
            or any(receipt.get(key) != value for key, value in pins.items())):
        raise ValueError("Mixed Base217 receipt differs from frozen schema, request or provenance")
    diagnostics = receipt.get("diagnostics")
    if not requests or not isinstance(diagnostics, list) or len(requests) != len(diagnostics):
        raise ValueError("Expected one mixed Base217 diagnostic per request")

    fields = ("benchmark", "candidate_id", "formula")
    eligible = {c.identity: c.formula for c in inventory}
    seen = set()
    for request, row in zip(requests, diagnostics):
        if (not isinstance(request, dict) or not isinstance(row, dict)
                or any(row.get(key) != request.get(key) for key in fields)):
            raise ValueError("Mixed Base217 diagnostic identity or order differs from its request")
        identity, formula = request.get("candidate_id"), request.get("formula")
        if (request.get("benchmark") != program or not isinstance(formula, str)
                or not isinstance(identity, str) or identity in seen
                or eligible.get(identity) != formula or parse_formula(formula).canonical() != formula
                or archive.candidate_id(program, formula) != identity):
            raise ValueError(f"Invalid, duplicate or foreign mixed Base217 candidate: {identity}")
        seen.add(identity)
    if any(c.identity not in seen for c in pool):
        raise ValueError("Mixed Base217 request must cover the eligible shortlist")

    release_hashes = release_descriptor_hashes(
        pins["frozen_cache_source_sha256"], columns, {row["formula"] for row in requests},
    )
    points, origins = {}, {}
    cold = 0
    for row in diagnostics:
        identity = row["candidate_id"]
        source = row.get("descriptor_source")
        descriptor_sha = row.get("descriptor_sha256")
        value = row.get("diagnostic_isolated_lut4")
        comparator = row.get("release_reference_isolated_lut4")
        if (not isinstance(descriptor_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", descriptor_sha)
                or type(value) not in (int, float) or not math.isfinite(value) or value < 0):
            raise ValueError(f"Invalid mixed Base217 descriptor or prediction for {identity}")
        release_sha = release_hashes.get(row["formula"])
        if release_sha is None:
            valid = (source == "exact_source_linux_diagnostic"
                     and "release_reference_isolated_lut4" in row and comparator is None)
            cold += 1
        else:
            valid = (source == "release_exact_cache" and descriptor_sha == release_sha
                     and type(comparator) in (int, float) and comparator == value)
        if not valid:
            raise ValueError(f"Mixed Base217 descriptor source or release comparator differs for {identity}")
        points[identity] = value
        origins[identity] = {
            "descriptor_source": source, "descriptor_sha256": descriptor_sha,
            "diagnostic_isolated_lut4": value, "release_reference_isolated_lut4": comparator,
        }
    if type(receipt.get("linux_cold_formula_count")) is not int or receipt["linux_cold_formula_count"] != cold:
        raise ValueError("Mixed Base217 cold formula count differs from validated origins")
    return points, origins, {
        **pins, "schema": receipt["schema"], "request_sha256": request_sha, "receipt_sha256": fingerprint,
        "diagnostic_count": len(diagnostics), "shortlist_count": len(pool), "linux_cold_formula_count": cold,
        "calibration_status": "uncalibrated",
    }


def stock_cycle_profile(path, source_path, program, placement_digest, placement, inventory, pool):
    profile, fingerprint = profile_json(path)
    if (
        profile.get("schema") != PROFILE_SCHEMA
        or profile.get("program") != program
        or profile.get("configuration") != archive.CONFIG
        or profile.get("placement_sha256") != placement_digest
        or profile.get("status") not in ("verified", "abstained")
    ):
        raise ValueError("Stock cycle profile does not match the selection snapshot")

    status = profile["status"]
    identity = {}
    trace_instructions = None
    if status == "verified":
        if source_path is None:
            raise ValueError("Stock cycle profile requires a matched stock receipt")
        source, source_digest = profile_json(source_path)
        identity = {key: source.get(key) for key in PROFILE_INPUTS}
        identity["stock_receipt_sha256"] = source_digest
        if (
            source.get("schema") != PROFILE_SOURCE_SCHEMA
            or source.get("program") != program
            or source.get("configuration") != archive.CONFIG
            or source.get("placement_sha256") != placement_digest
            or any(
                not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
                or profile.get(key) != value
                for key, value in identity.items()
            )
        ):
            raise ValueError("Stock cycle profile does not match the selected stock receipt")
        window = source.get("trace_window")
        reported_window = profile.get("trace_window")
        if not isinstance(window, dict) or reported_window != window:
            raise ValueError("Stock cycle profile trace window does not match the selected stock receipt")
        fields = ("instret_start", "instret_stop", "trace_instructions")
        start, stop, trace_instructions = (
            window.get(key) for key in fields
        )
        if (
            not all(type(value) is int for value in (start, stop, trace_instructions))
            or not all(type(reported_window.get(key)) is int for key in fields)
            or not (0 <= start < 2**32 and 0 <= stop < 2**32 and trace_instructions > 0)
            or (stop - start) % (2**32) != trace_instructions + 1
        ):
            raise ValueError("Invalid stock receipt trace window")
    elif any(
        profile.get(key) is not None
        for key in (*PROFILE_INPUTS, "stock_receipt_sha256", "trace_window")
    ):
        raise ValueError("Abstained stock cycle profile carries unexpected provenance")

    reason = profile.get("reason")
    if status == "abstained" and (not isinstance(reason, str) or not reason.strip()):
        raise ValueError("Missing stock cycle profile abstention reason")
    rows = profile.get("candidates")
    if not isinstance(rows, dict) or rows.keys() != {c.identity for c in inventory}:
        raise ValueError("Stock cycle profile candidate identities differ from placement")
    shortlist = {c.identity for c in pool}
    estimates, diagnostics = {}, {}
    for c in inventory:
        row = rows[c.identity]
        if (
            not isinstance(row, dict) or row.get("formula") != c.formula
            or any(
                type(row.get(key)) is not int or row[key] != getattr(c, key)
                for key in ("size", "executed_sites", "saved")
            )
        ):
            raise ValueError(f"Stock cycle profile row differs from placement for {c.identity}")

        row_status, row_reason = row.get("status"), row.get("reason")
        histogram = row.get("shift_amount_histogram")
        if row_status == "abstained":
            if not isinstance(row_reason, str) or not row_reason.strip() or histogram is not None:
                raise ValueError(f"Invalid stock cycle profile abstention for {c.identity}")
            correction = 0
        elif status == "verified" and row_status == "profiled":
            placed = placement[c.identity]
            nodes = list(operations(parse_formula(c.formula)))
            shifts = [node for node in nodes if node.value in ("sll", "srl", "sra")]
            if (
                len(shifts) != 1 or not depends_on_input(shifts[0].children[1])
                or len(nodes) != c.size or not reconciled_shift_placement(placed)
                or not isinstance(histogram, list) or len(histogram) != 32
                or any(type(n) is not int or n < 0 for n in histogram)
                or sum(histogram) != c.saved // (c.size - 1) or sum(histogram) > trace_instructions
            ):
                raise ValueError(f"Invalid stock shift histogram for {c.identity}")
            correction = sum(n * (shift_steps(amount) - 5) for amount, n in enumerate(histogram))
        else:
            raise ValueError(f"Invalid stock cycle profile status for {c.identity}")

        if c.identity in shortlist or row_status == "profiled":
            uniform = estimated_cycles_saved(c.formula, c.size, c.saved)
            estimates[c.identity] = uniform + correction
            diagnostics[c.identity] = {
                "status": row_status,
                "uniform_cycles_saved": uniform,
                "estimated_cycles_saved": estimates[c.identity],
            }
            if row_status == "abstained":
                diagnostics[c.identity]["reason"] = row_reason

    return estimates, {
        "profile_sha256": fingerprint,
        "placement_sha256": placement_digest,
        **identity,
        "status": status,
        **({"reason": reason} if status == "abstained" else {}),
        "candidates": diagnostics,
    }


def retained_input_placement(rows):
    modes = {row.get("retained_input_root", "False") for row in rows}
    if modes not in ({"True"}, {"False"}):
        raise ValueError("Expected one firmware placement mode for this program")
    return modes == {"True"}


def placement_inventory(placement_rows, program):
    inventory, placement = [], {}
    for r in placement_rows:
        if r["program"] != program:
            continue
        f = r["formula"]
        identity = archive.candidate_id(program, f)
        placement[identity] = r
        inventory.append(
            archive.Candidate(
                program,
                f,
                identity,
                int(r["rank"]),
                int(r["placeable_sites_executed"]),
                int(r["placeable_saved"]),
                None,
                int(r["size"]),
            )
        )
    if not inventory:
        raise ValueError(f"No placement rows for program {program}")
    if len(inventory) != len(placement):
        raise ValueError(f"Expected distinct placement candidate identities for {program}")
    return inventory, placement


def invariant_pool(inventory, rows, program, site_path, *, frequency=False):
    """Add proven one-word implementations after constructing the ordinary shortlist."""
    pool = archive.shortlist(inventory)[program]
    if site_path is None:
        return pool
    doc = json.loads(site_path.read_bytes())

    def sha(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None

    rows = tuple(rows)
    if (not isinstance(doc, dict) or doc.get("schema") != "isaforge.stock-invariant-mul.v1"
            or doc.get("program") != program or not all(sha(doc.get(k)) for k in
                ("stock_elf_sha256", "stock_flat_sha256", "timed_pcs_sha256"))
            or any({r.get(key) for r in rows} != {doc[key]} for key in ("stock_flat_sha256", "timed_pcs_sha256"))):
        raise ValueError("Invariant multiply sites and ordinary placements must identify the same stock firmware and trace")
    sites, images = doc.get("sites"), doc.get("patched_flat_sha256_by_formula")
    if not isinstance(sites, list) or not isinstance(images, dict):
        raise ValueError("Invalid invariant multiply site receipt")
    groups, used_pcs = defaultdict(list), set()
    for site in sites:
        if not isinstance(site, dict):
            raise ValueError("Invalid invariant multiply site")
        fields = ("pc", "runs", "stock_word", "constant", "custom_rd", "variable_reg")
        if any(type(site.get(k)) is not int for k in fields):
            raise ValueError("Expected integer invariant multiply site fields")
        pc, runs, word, constant, rd, variable = (site[k] for k in fields)
        formula = formula_for_constant(constant)
        if (not 0 <= pc < 2**32 or pc % 4 or pc in used_pcs or runs <= 0
                or not 0 <= constant < 2**32 or site.get("formula") != formula
                or not 0 <= word < 2**32 or word & 0xfe00707f != 0x02000033
                or not 0 < rd == (word >> 7) & 31 or not 0 < variable <= 31
                or variable not in ((word >> 15) & 31, (word >> 20) & 31)):
            raise ValueError("Invalid or duplicate proved scalar multiply site")
        used_pcs.add(pc)
        groups[formula].append(runs)
    if (type(doc.get("timed_pc_count")) is not int or doc["timed_pc_count"] <= 0
            or sum(map(sum, groups.values())) > doc["timed_pc_count"]):
        raise ValueError("Proved executions exceed the stock trace")
    if set(groups) != set(images) or not all(sha(h) and h != doc["stock_flat_sha256"] for h in images.values()):
        raise ValueError("Missing or mismatched one-word replacement firmware")
    by_formula = {c.formula: c for c in pool}
    ordinary = {c.formula: c for c in inventory if c.executed_sites > 0}
    for formula, counts in sorted(groups.items()):
        candidate = archive.Candidate(program, formula, archive.candidate_id(program, formula),
                                      len(inventory) + 1, len(counts), 0, None, size=1,
                                      scalar_mul_runs=sum(counts), candidate_firmware_sha256=images[formula])
        # Each physical instruction gets one firmware choice and one paid opportunity.
        # Ordinary fusion wins a tie. Summing the two gains would count overlapping PCs twice.
        original = ordinary.get(formula)
        if original is not None and (frequency or original.cycle_savings() >= candidate.cycle_savings()):
            by_formula[formula] = original
        else:
            by_formula[formula] = candidate
    return list(by_formula.values())


def mixed_request(placement_path, program, invariant_mul_sites=None):
    """Return the eligible formulas in the same order used to form the ranking pool."""
    inventory, rows = placement_inventory(archive.rows(placement_path), program)
    request = []
    for candidate in invariant_pool(inventory, rows.values(), program, invariant_mul_sites):
        if parse_formula(candidate.formula).canonical() != candidate.formula:
            raise ValueError(f"Noncanonical placement formula: {candidate.formula}")
        request.append({"benchmark": program, "candidate_id": candidate.identity, "formula": candidate.formula})
    return request


def rank_decisions(args, caps, allowances):
    """Verify one set of inputs and rank its cap and allowance grid."""
    profile_path = getattr(args, "stock_cycle_profile", None)
    profile_source = getattr(args, "stock_profile_receipt", None)
    if profile_source is not None and profile_path is None:
        raise ValueError("--stock-profile-receipt requires --stock-cycle-profile")
    mixed_path = getattr(args, "base_mixed_diagnostics", None)
    mixed_request = getattr(args, "base_mixed_request", None)
    if (mixed_path is None) != (mixed_request is None):
        raise ValueError("--base-mixed-diagnostics and --base-mixed-request must be supplied together")
    if profile_path is None:
        placement_rows = archive.rows(args.placement)
    else:
        placement_payload = args.placement.read_bytes()
        placement_rows = list(csv.DictReader(io.StringIO(placement_payload.decode(), newline="")))

    inventory, placement = placement_inventory(placement_rows, args.program)
    original = public_points(args.original_points, args.program, inventory)
    resource = public_points(args.resource_points, args.program, inventory)
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    offset, support = overhead_fold(
        args.program, {c.formula for c in inventory}, sweep, isolated_training_labels()
    )
    pool = archive.shortlist([replace(c, isolated_prediction=original.get(c.identity)) for c in inventory])[
        args.program
    ]
    pool = corrected(pool, resource, offset)

    methods = {policy: (pool, policy, None, {}) for policy in POLICIES}
    extra = {}
    if retained_input_placement(placement.values()):
        extra["retained_input_root"] = True
    if profile_path is not None:
        estimates, source = stock_cycle_profile(
            profile_path, profile_source, args.program, archive.digest(placement_payload),
            placement, inventory, pool,
        )
        methods[PROFILE_POLICY] = (pool, "integrated_cycle", lambda c: estimates[c.identity], {})
        extra["stock_cycle_profile_input"] = source
    if getattr(args, "base_shadow_predictions", None) is not None:
        points, fingerprint = base_shadow_points(args.base_shadow_predictions, args.program, inventory)
        annotations = {c.identity: {"base_isolated_lut4": points.get(c.identity)} for c in pool}
        methods["base217_shadow"] = (corrected(pool, points, offset), "integrated_cycle", None, annotations)
        extra["base_shadow_input"] = {
            "receipt_sha256": fingerprint,
            "shortlist_count": len(pool),
            "missing_shortlist_predictions": [c.identity for c in pool if c.identity not in points],
        }
    if mixed_path is not None:
        points, origins, source = mixed_base_points(mixed_path, mixed_request, args.program, inventory, pool)
        methods[MIXED_BASE_POLICY] = (corrected(pool, points, offset), "integrated_cycle", None, origins)
        extra["base_mixed_shadow_input"] = source
    stock_cycles = getattr(args, "stock_cycles", None)
    if stock_cycles is not None and stock_cycles <= 0:
        raise ValueError("Stock cycles must be positive")

    def picks(candidates, policy, cap, allowance, cycle_estimate, annotations):
        return [
            {
                "candidate_id": c.identity,
                "formula": c.formula,
                "size": c.size,
                "saved": c.saved,
                "estimated_cycles_saved": (
                    estimated_cycles_saved(c.formula, c.size, c.saved)
                    if cycle_estimate is None else cycle_estimate(c)
                ),
                "original_point": c.isolated_prediction,
                "integrated_point": c.integrated_prediction,
                **annotations.get(c.identity, {}),
            }
            for c in archive.ranking(candidates, policy, cap, cycle_estimate=cycle_estimate)[:allowance]
        ]

    def decide(cap, allowance):
        ordered = {name: picks(candidates, policy, cap, allowance, estimate, annotations)
                   for name, (candidates, policy, estimate, annotations) in methods.items()}
        details = extra.copy()
        if getattr(args, "probe_cache", None) is not None:
            screened, receipts = screen(pool, cap, allowance, offset, ProbeCache(args.probe_cache, args.yosys))
            ordered["targeted_mapping"] = picks(screened, "integrated_cycle", cap, allowance, None, {})
            details["isolated_mapping_probes"] = receipts
        if getattr(args, "software_alternatives", False):
            from isaforge.software_dominance import direct_input

            for candidates in ordered.values():
                for entry in candidates:
                    projection = direct_input(entry["formula"])
                    if projection is not None:
                        entry["software_alternative"] = {
                            "direct_input": projection,
                            "local_site_check": "Verify placement, intermediate liveness and both register bindings in the assembly.",
                        }
        if stock_cycles is not None:
            details["stock_cycles"] = stock_cycles
            for candidates in ordered.values():
                for entry in candidates:
                    saved = entry["estimated_cycles_saved"]
                    # S = (B / (B - saved)) * min(1, F_candidate / F_stock).
                    entry["break_even_clock_drop_fraction"] = (
                        saved / stock_cycles if 0 <= saved < stock_cycles else None
                    )
        return {
            "program": args.program,
            "config": archive.CONFIG,
            "cap": cap,
            "allowance": allowance,
            "median_offset": offset,
            "calibration_builds": [r["build"] for r in support],
            "policies": ordered,
            **details,
        }

    return [decide(cap, allowance) for cap in caps for allowance in allowances]


def rank(args):
    write_json(args.output, rank_decisions(args, (args.cap,), (args.builds,))[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("--output", type=Path, default=OUT)
    request = sub.add_parser("mixed-request", help="Emit the ordered eligible shortlist for mixed Base217 inference")
    request.add_argument("--placement", type=Path, required=True, help="Program placement CSV used by rank")
    request.add_argument("--program", required=True)
    request.add_argument("--invariant-mul-sites", type=Path, help="Include proven one-word stock multiply replacements")
    request.add_argument("--output", type=Path, required=True, help="Write the ordered JSON request array")
    live = sub.add_parser("rank")
    live.add_argument("--placement", type=Path, required=True)
    live.add_argument("--program", required=True)
    live.add_argument("--original-points", type=Path, required=True)
    live.add_argument("--resource-points", type=Path, required=True)
    live.add_argument("--cap", type=int, action="append", required=True,
                      help="Integrated LUT4 cap. Repeat to request a grid.")
    live.add_argument("--builds", type=int, choices=(1, 2, 3), action="append", required=True,
                      help="Build allowance. Repeat to request a grid.")
    live.add_argument("--output", type=Path, required=True)
    live.add_argument(
        "--base-shadow-predictions", type=Path,
        help="Also rank using the uncalibrated isolated-area receipt from scripts/predict.py --model base",
    )
    live.add_argument(
        "--base-mixed-diagnostics", type=Path, help="Add a research shadow policy using a frozen mixed Base217 receipt"
    )
    live.add_argument(
        "--base-mixed-request", type=Path, help="Original ordered candidate request scored by the mixed receipt"
    )
    live.add_argument(
        "--stock-cycles", type=int, help="Matched stock cycle count for the pre-build clock tolerance"
    )
    live.add_argument(
        "--stock-cycle-profile", type=Path, help="Enable the stock-profiled integrated cycle comparison"
    )
    live.add_argument(
        "--stock-profile-receipt", type=Path, help="Independently selected stock trace and placement receipt"
    )
    live.add_argument(
        "--software-alternatives", action="store_true", help="Annotate picks that return a direct input"
    )
    screened = sub.add_parser("screen-replay")
    screened.add_argument("--output", type=Path, required=True)
    screened.add_argument("--probe-cache", type=Path, required=True)
    live.add_argument("--probe-cache", type=Path, help="Enable the targeted mapping policy")
    for command in (screened, live):
        command.add_argument(
            "--yosys", type=Path, help="Pinned OSS CAD Suite launcher. Omit for receipt-only replay."
        )
    args = parser.parse_args()
    if getattr(args, "yosys", None) and not args.probe_cache:
        parser.error("--yosys requires --probe-cache")
    if args.mode == "replay":
        replay(args.output)
    elif args.mode == "screen-replay":
        replay_screen(args.output, ProbeCache(args.probe_cache, args.yosys))
    elif args.mode == "mixed-request":
        try:
            candidates = mixed_request(args.placement, args.program, args.invariant_mul_sites)
        except ValueError as exc:
            parser.error(str(exc))
        write_json(args.output, candidates)
    else:
        if any(cap < 0 for cap in args.cap):
            parser.error("cap must be nonnegative")
        decisions = rank_decisions(args, args.cap, args.builds)
        write_json(args.output, decisions[0] if len(decisions) == 1 else {"decisions": decisions})
