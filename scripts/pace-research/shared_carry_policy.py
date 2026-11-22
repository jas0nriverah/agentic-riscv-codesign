"""Rank measured signed-16 multiplier cores using proved stock-trace execution counts."""

import argparse
from dataclasses import asdict, dataclass
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results/cpu-node-pace"
PROTOCOL = "3812ed2bed77450d52f2c57b938d886feec38e2b00924cd554edaabbcb1b0b27"
EVALUATION = "b61364021ebbebf77b074aa3c8e7ee6385a3ca33dd3f477d368e7c5e9c979495"
RELEASED_CACHE_SHA256 = "7d279c098c7e1af8135bae32dbed0419c242aa6cdecfd17af8d8afdef3771e85"
ORIGINAL_EDN = "166c2d6985cad7fc65194bba540aa4f23e932c4d1d50450d5ff41b5d533994c6"
H264_REPLAY_PROTOCOL = "104b8a1bb360c2700eb2d5b8a875fd693f244b327c7aba31df1130402bfb3fee"
H264_PROOF = "488f5e4cb4f33730e2bb46966750ab8da9e9fcb68d4bc8cfa23976aa21b1bf6f"
FORMULA = "mul(srai(slli(in0,16),16),srai(slli(in1,16),16))"
STOCK_SERVICE_CYCLES = 40
SERIAL_SERVICE_CYCLES = 21


@dataclass(frozen=True)
class Workload:
    name: str
    stock_cycles: int
    proved_executions: int
    stock_flat_sha256: str
    proved_stock_trace_sha256: str
    evidence_sha256: str
    scope: str


@dataclass(frozen=True)
class Core:
    name: str
    implementation_id: str
    configuration_sha256: str
    formula: str | None
    service_cycles: int
    integrated_luts: int
    median_mhz: float


def require(condition, message):
    if not condition:
        raise ValueError(message)


def is_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def pinned_json(path, pin):
    from verify_edn_serial import invalid_constant, unique_keys

    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == pin, f"Evidence digest mismatch for {path.name}")
    return json.loads(raw, object_pairs_hook=unique_keys, parse_constant=invalid_constant)


def score(stock_cycles, cycles, stock_clock, clock):
    return Fraction(stock_cycles, cycles) * min(
        1, Fraction(str(clock)) / Fraction(str(stock_clock))
    )


def rank(workload, stock, alternatives, cap):
    """Use only prebuild workload facts and previously authenticated physical results."""
    require(type(cap) is int and cap >= 0, "Invalid integrated LUT4 cap")
    require(type(workload.stock_cycles) is int and workload.stock_cycles > 0
            and type(workload.proved_executions) is int and workload.proved_executions >= 0
            and workload.proved_executions * STOCK_SERVICE_CYCLES <= workload.stock_cycles
            and all(map(is_digest, (workload.stock_flat_sha256,
                                    workload.proved_stock_trace_sha256, workload.evidence_sha256))),
            "Invalid prebuild workload evidence")
    require(stock.formula is None and type(stock.service_cycles) is int
            and stock.service_cycles == STOCK_SERVICE_CYCLES,
            "Invalid stock core")
    cycles = workload.stock_cycles - workload.proved_executions * (STOCK_SERVICE_CYCLES - SERIAL_SERVICE_CYCLES)
    require(cycles > 0, "Projected execution savings exceed the stock window")

    rows, seen = [], set()
    for core in (stock, *alternatives):
        is_stock = core is stock
        require(core.configuration_sha256 == stock.configuration_sha256
                and is_digest(core.configuration_sha256)
                and is_digest(core.implementation_id) and core.implementation_id not in seen,
                "Core identity or measured hardware configuration mismatch")
        require(is_stock or (core.formula == FORMULA and type(core.service_cycles) is int
                             and core.service_cycles == SERIAL_SERVICE_CYCLES),
                "Serial formula or verified service latency mismatch")
        require(type(core.integrated_luts) is int and core.integrated_luts > 0
                and type(core.median_mhz) in (float, int) and 0 < core.median_mhz < float("inf"),
                "Invalid physical measurement")
        seen.add(core.implementation_id)
        projected = workload.stock_cycles if is_stock else cycles
        delta = core.integrated_luts - stock.integrated_luts
        estimate = score(workload.stock_cycles, projected, stock.median_mhz, core.median_mhz)
        eligible = delta <= cap and (is_stock or workload.proved_executions > 0)
        rows.append((not eligible, -estimate, not is_stock, delta, core.implementation_id,
                     dict(core=core.name, implementation_id=core.implementation_id,
                          projected_cycles=projected, integrated_lut4_delta=delta,
                          median_mhz=core.median_mhz, timing_adjusted_projection=float(estimate),
                          within_cap=delta <= cap, eligible=eligible)))
    ordered = [row[-1] for row in sorted(rows, key=lambda row: row[:-1])]
    return dict(workload=asdict(workload), selected=ordered[0]["core"],
                selected_implementation_id=ordered[0]["implementation_id"], ranking=ordered)


def archived_workloads():
    fir_pin = "f882bd0ae4e600f213f3ee6d10456a6909db6874c708413c39303b8136ce4a50"
    mat_pin = "701c99fffa4607100c600e9c20348cfadd0dd7bd744454de76f6331a682d8a6f"
    video_pin = "97caa95f97494f9b1b4f351914e5423a154811d522c8da5553a2460f38f9b000"
    fir = pinned_json(RESULTS / "software/edn-fir-unroll.json", fir_pin)
    mat = pinned_json(RESULTS / "software/matmult-four-column-typed.json", mat_pin)
    heldout = RESULTS / "heldout-transfer"
    video = pinned_json(heldout / "h264-stock-picorv32-timing.json", video_pin)
    proof = pinned_json(heldout / "development/h264-serial-protocol.json", H264_PROOF)
    mat_proof = mat["generic_signed16_proof"]
    mat_runs = sum(site["runs"] for site in mat_proof["sites"])
    require(mat_runs == mat_proof["timed_mul_executions"] and mat["full_generic_site_coverage"] is True
            and mat["pico_flat_sha256"] == mat_proof["stock_flat_sha256"],
            "Typed matmult proof disagrees with the archived certified coverage")
    require(video["firmware"]["pico_flat_sha256"] == proof["stock_pico_flat_sha256"]
            and video["firmware"]["invocation_pc_sha256"] == proof["ordered_invocation_pcs_sha256"]
            and sum(site["runs"] for site in proof["site_replacements"]) == proof["expected_custom_completions"],
            "H.264 site evidence does not match its stock firmware and timed trace")
    workloads = [
        Workload("matmult-four-column-typed", mat["stock_after"]["window_cycles"],
                 mat_runs, mat_proof["stock_flat_sha256"],
                 mat_proof["timed_pcs_sha256"], mat_pin, "typed four-column"),
        Workload("h264", video["cycles"]["window_cycles"], proof["expected_custom_completions"],
                 proof["stock_pico_flat_sha256"], proof["ordered_invocation_pcs_sha256"],
                 H264_PROOF, "post-holdout three-site development diagnostic"),
    ]
    for name, key, scope in (("edn-fir-unrolled", "unrolled", "FIR-unrolled"),
                             ("edn", "stock", "original EDN control")):
        row = fir["variants"][key]
        workloads.append(Workload(name, row["stock_cpu"]["window_cycles"], row["certified_signed16_executions"],
                                  row["pico_flat_sha256"], row["pico_roi_pcs_sha256"], fir_pin, scope))
    return sorted(workloads, key=lambda workload: workload.name)


def physical_core(name, identity, measurement, seeds, stock=False):
    clocks = measurement["seed_mhz"]
    require(set(clocks) == {str(seed) for seed in seeds}
            and all(type(clock) in (float, int) and 0 < clock < float("inf") for clock in clocks.values())
            and measurement["median_mhz"] == median(clocks.values())
            and is_digest(measurement["mapped_netlist_sha256"]),
            f"Incomplete or mismatched routed clock evidence for {name}")
    return Core(name, identity, PROTOCOL, None if stock else FORMULA,
                STOCK_SERVICE_CYCLES if stock else SERIAL_SERVICE_CYCLES,
                measurement["luts"], measurement["median_mhz"])


def trusted_cores(protocol, physical, hard):
    config = protocol["hardware"]
    require(physical["status"] == "complete" and physical["trusted_receipt_pin_checked"] is True
            and physical["receipt_sha256"] == protocol["baseline_receipt_sha256"]
            and physical["manifest_sha256"] == protocol["baseline_manifest_sha256"]
            and all(physical[key] == config[key] for key in ("fpga", "constraint_mhz", "route_seeds")),
            "Historical physical archive does not match the frozen protocol")
    stock_row, lut_row = (physical["cores"][key] for key in ("stock", "candidate"))
    seeds = config["route_seeds"]
    stock = physical_core("stock", stock_row["mapped_netlist_sha256"], stock_row, seeds, stock=True)
    lut = physical_core("lut-carry", protocol["baseline_implementation_id"], lut_row, seeds)
    if hard is None:
        return stock, [lut]
    require(hard["status"] in {"complete", "over_cap"}
            and hard["implementation_id"] == protocol["implementation_id"]
            and hard["baseline_implementation_id"] == protocol["baseline_implementation_id"]
            and hard["latency_unchanged"] is True
            and hard["clock_edges_capture_through_ready_inclusive"] == 17
            and all(hard[key] == config[key] for key in ("fpga", "constraint_mhz", "route_seeds"))
            and hard["cap_integrated_lut4"] == protocol["primary_cap"],
            "Hard-carry implementation is missing matched integrated or latency evidence")
    for expected, fresh in ((stock_row, hard["stock"]), (lut_row, hard["lut_serial"])):
        require(all(expected[key] == fresh[key] for key in ("luts", "seed_mhz", "median_mhz"))
                and expected["mapped_netlist_sha256"] ==
                fresh.get("archived_mapped_netlist_sha256", fresh["mapped_netlist_sha256"]),
                "Hard-carry baseline does not match archived physical evidence")
    return stock, [lut, physical_core("hard-carry", hard["implementation_id"], hard["hard_carry"], seeds)]


def measured_cycles(result, core_name, workload, stock, files, stock_run, candidate_run):
    require(stock_run["window_cycles"] == workload.stock_cycles
            and stock_run["exit_word"] == candidate_run["exit_word"] == 1
            and workload.stock_flat_sha256 in files.values(),
            f"Outcome uses different stock firmware or timed region for {workload.name}")
    row = next(row for row in result["ranking"] if row["core"] == core_name)
    cycles = candidate_run["window_cycles"]
    require(type(cycles) is int and cycles > 0, "Invalid verified cycle count")
    return dict(window_cycles=cycles, forecast_error_cycles=cycles - row["projected_cycles"],
                timing_adjusted_speedup=float(score(workload.stock_cycles, cycles,
                                                    stock.median_mhz, row["median_mhz"])))


def verify_historical_outcomes(rankings, workloads, stock, historical, protocol):
    for w in workloads:
        if w.name == "h264":
            replay = pinned_json(RESULTS / "heldout-transfer/development/h264-serial-replay.json",
                                 "8c90a416b4f2a864b65d81b6a8e2015441a701a84dc253239474677650cdf1c1")
            row = replay["runs"]
            require(replay["status"] == "complete" and replay["development_protocol_sha256"] == w.evidence_sha256
                    and replay["hardware_receipt_sha256"] == historical["physical"]["receipt_sha256"]
                    and row["candidate_three_site"]["accepted_product_checks"] == w.proved_executions,
                    "H.264 replay does not match the historical proof and hardware")
            files, stock_run, candidate_run = replay["image_sha256"], row["stock_stock"], row["candidate_three_site"]
        elif w.name == "edn":
            baseline = pinned_json(RESULTS / "shared-serial-measurement/validation.json", ORIGINAL_EDN)
            manifest = pinned_json(RESULTS / "narrow-multiply/prepared.json", protocol["baseline_manifest_sha256"])
            row = baseline["workloads"]["edn"]
            require(row["status"] == "complete", "Unverified historical EDN run")
            files, stock_run, candidate_run = manifest["files_sha256"], row["stock"], row["candidate"]
        elif w.name in historical["workloads"]:
            row = historical["workloads"][w.name]
            require(row["status"] == "complete", f"Unverified historical run for {w.name}")
            files, stock_run, candidate_run = row["files_sha256"], row["stock"], row["candidate"]
        else:
            continue
        rankings[w.name]["verified_outcomes"] = {
            "lut-carry": measured_cycles(rankings[w.name], "lut-carry", w, stock, files, stock_run, candidate_run)
        }


def verify_hard_outcomes(rankings, workloads, stock, hard):
    for w in workloads:
        if w.name not in hard["workloads"]:
            continue
        row = hard["workloads"][w.name]
        results = rankings[w.name]["verified_outcomes"]
        results["hard-carry"] = measured_cycles(
            rankings[w.name], "hard-carry", w, stock, row["files_sha256"], row["stock"], row["hard_carry"]
        )


def finder_workload(sites, stock_receipt, stock_core, stock_csv=None):
    """Bind the generic finder output to independent stock trace and cycle evidence."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from replay_selection_headroom import signed16_inventory
    from hw.engine.route_gate import read_stock_baseline
    from verify_edn_serial import digest

    stock_path, stock_pin = stock_receipt
    stock = pinned_json(Path(stock_path), stock_pin)
    require(stock["configuration_sha256"] == PROTOCOL, "Stock receipt does not match the cache configuration")
    cycles = stock.get("stock_cycles")
    if stock_csv is not None:
        require(cycles is None and digest(stock_csv) == stock["stock_csv_sha256"],
                "Stock CSV does not match the trusted receipt")
        row = read_stock_baseline(stock_csv, stock["program"])
        require(float(row["fmax_mhz"]) == stock_core.median_mhz,
                "Stock baseline clock differs from the measured implementation cache")
        if row.get("luts"):
            require(int(row["luts"]) == stock_core.integrated_luts,
                    "Stock baseline area differs from the measured implementation cache")
        cycles = int(row["cycles"])
    _, details = signed16_inventory(sites, [stock], stock["program"], 0)
    require(details["sites_sha256"] == stock["sites_sha256"], "Signed-16 proof differs from its trusted receipt")
    return Workload(stock["program"], cycles, details["proved_executions"], stock["stock_flat_sha256"],
                    stock["timed_pcs_sha256"], stock_pin, "generic signed-16 stock-trace proof")


def verify_h264_outcome(result, workload, stock, receipt, projection_sha):
    path, pin = receipt
    replay = pinned_json(Path(path), pin)
    decision = result["workloads"][workload.name]
    hard = next(row for row in decision["ranking"] if row["core"] == "hard-carry")
    require(replay["status"] == "complete"
            and replay["schema"] == "isaforge-h264-hard-carry-replay-v1"
            and replay["h264_protocol_sha256"] == H264_REPLAY_PROTOCOL
            and replay["hardware_protocol_sha256"] == PROTOCOL
            and replay["hardware_receipt_sha256"] == result["hardware_receipt_sha256"]
            and replay["implementation_id"] == hard["implementation_id"]
            and replay["pre_replay_decision_sha256"] == projection_sha
            and replay["pre_replay_implementation_id"] == decision["selected_implementation_id"],
            "H.264 replay does not match its frozen pre-replay projection and hard-carry implementation")
    row = replay["runs"]
    require(row["candidate_three_site"]["accepted_product_checks"] == workload.proved_executions,
            "H.264 replay did not verify the predicted number of replacements")
    decision["verified_outcomes"]["hard-carry"] = measured_cycles(
        decision, "hard-carry", workload, stock, replay["image_sha256"], row["stock_stock"],
        row["candidate_three_site"]
    )
    return pin


def measured_selection(decision, stock):
    outcomes = decision["verified_outcomes"]
    opted = [row for row in decision["ranking"] if row["eligible"] and row["core"] != "stock"]
    if all(row["core"] in outcomes for row in opted):
        stock_cycles = decision["workload"]["stock_cycles"]
        ranked = [(-1, False, 0, stock.implementation_id, stock.name)]
        for row in opted:
            cycles = outcomes[row["core"]]["window_cycles"]
            measured = score(stock_cycles, cycles, stock.median_mhz, row["median_mhz"])
            ranked.append((-measured, True, row["integrated_lut4_delta"], row["implementation_id"], row["core"]))
        best = min(ranked)
        decision["verified_selection"] = best[-1]
        decision["verified_best_speedup"] = float(-best[0])


def replay(evidence=None, prebuild=None, cap=None, *, receipt_sha256=None, compare_outcomes=False,
           sites=None, stock_csv=None, h264_replay=None, released_cache=False):
    protocol = pinned_json(RESULTS / "hard-carry/protocol.json", PROTOCOL)
    historical_path = RESULTS / "shared-serial-measurement/evaluation.json"
    physical = pinned_json(historical_path, EVALUATION)["physical"]
    hard = None
    if released_cache:
        require(evidence is None and receipt_sha256 is None and not compare_outcomes,
                "Released cache accepts projection-only inputs without a raw hardware receipt")
        hard = pinned_json(RESULTS / "hard-carry/physical.json", RELEASED_CACHE_SHA256)
        receipt_sha256 = hard["receipt_sha256"]
        require(is_digest(receipt_sha256), "Released cache lacks authenticated hardware receipt identity")
    elif evidence is not None:
        from verify_hard_carry import verify_physical

        require(is_digest(receipt_sha256), "A trusted hard-carry receipt SHA-256 is required")
        hard = verify_physical(evidence)
        require(hard["status"] in ("complete", "over_cap"), hard.get("reason", "Unverified hard-carry hardware"))
        require(hard["receipt_sha256"] == receipt_sha256, "Hard-carry evidence differs from its trusted receipt")
    stock, alternatives = trusted_cores(protocol, physical, hard)
    if sites is not None:
        require(prebuild is not None, "The finder proof requires a matched stock receipt")
        workloads = [finder_workload(sites, prebuild, stock, stock_csv)]
    elif prebuild is None:
        workloads = archived_workloads()
    else:
        path, digest = prebuild
        supplied = pinned_json(Path(path), digest)
        require(supplied["configuration_sha256"] == PROTOCOL and supplied["formula"] == FORMULA,
                "Supplied prebuild proof configuration or formula mismatch")
        workloads = [Workload(**row, evidence_sha256=digest) for row in supplied["workloads"]]
        require(workloads and len({w.name for w in workloads}) == len(workloads), "Invalid workload inventory")
    cap = protocol["primary_cap"] if cap is None else cap
    rankings = {w.name: rank(w, stock, alternatives, cap) for w in workloads}
    result = dict(schema="isaforge-shared-carry-policy-v1", configuration_sha256=PROTOCOL,
                  cap_integrated_lut4=cap, formula=FORMULA, new_hardware_builds=0,
                  hardware_receipt_sha256=receipt_sha256, baseline_receipt_sha256=protocol["baseline_receipt_sha256"],
                  stock_service_cycles=STOCK_SERVICE_CYCLES, serial_service_cycles=SERIAL_SERVICE_CYCLES,
                  workloads=rankings)
    if compare_outcomes and prebuild is None:
        projection = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode()
        projection_sha = hashlib.sha256(projection).hexdigest()
        result["projection_sha256"] = projection_sha
        historical = pinned_json(historical_path, EVALUATION)
        verify_historical_outcomes(rankings, workloads, stock, historical, protocol)
        if hard is not None:
            from verify_hard_carry import verify

            measured = verify(evidence)
            require(measured["status"] in ("complete", "over_cap"),
                    measured.get("reason", "Unverified hard-carry outcomes"))
            require(measured["receipt_sha256"] == receipt_sha256, "Hard-carry outcome receipt changed")
            verify_hard_outcomes(rankings, workloads, stock, measured)
        if h264_replay is not None:
            require(hard is not None, "H.264 hard-carry comparison requires the matched hardware")
            video = next(w for w in workloads if w.name == "h264")
            result["h264_replay_sha256"] = verify_h264_outcome(result, video, stock, h264_replay, projection_sha)
        for decision in rankings.values():
            measured_selection(decision, stock)
    return result


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="For --sites, the pinned stock JSON must contain configuration_sha256, program, "
               "stock_flat_sha256, timed_pcs_sha256, sites_sha256 and stock_cycles. "
               "To use --stock-csv, supply stock_csv_sha256 instead of stock_cycles.",
    )
    parser.add_argument("--evidence", type=Path, help="Completed hard-carry integrated measurement")
    parser.add_argument("--released-cache", action="store_true",
                        help="Rank from the pinned release cache of verified integrated measurements")
    parser.add_argument("--receipt-sha256", help="Trusted SHA-256 of the hard-carry measurement receipt")
    parser.add_argument("--prebuild", nargs=2, metavar=("JSON", "SHA256"),
                        help="Authenticated prebuild workload receipt and trusted SHA-256")
    parser.add_argument("--sites", type=Path,
                        help="Generic find_signed16_multiply proof matched by the supplied prebuild receipt")
    parser.add_argument("--stock-csv", type=Path, help="Verified baseline CSV pinned by the prebuild receipt")
    parser.add_argument("--compare-outcomes", action="store_true",
                        help="Compare the completed projections with available verified workloads")
    parser.add_argument("--h264-replay", nargs=2, metavar=("JSON", "SHA256"),
                        help="Pinned H.264 hard-carry receipt collected after the projection")
    parser.add_argument("--cap", type=int, help="Integrated LUT4 delta cap")
    args = parser.parse_args()
    if args.released_cache and (args.evidence or args.compare_outcomes):
        parser.error("--released-cache is a projection-only alternative to --evidence")
    if bool(args.evidence) != bool(args.receipt_sha256):
        parser.error("--evidence and --receipt-sha256 are required together")
    if args.stock_csv and not args.sites:
        parser.error("--stock-csv requires --sites")
    if args.h264_replay and (not args.compare_outcomes or not args.evidence or args.prebuild):
        parser.error("--h264-replay requires a matched hardware receipt and archived outcome comparison")
    result = replay(args.evidence, args.prebuild, args.cap, receipt_sha256=args.receipt_sha256,
                    compare_outcomes=args.compare_outcomes, sites=args.sites, stock_csv=args.stock_csv,
                    h264_replay=args.h264_replay, released_cache=args.released_cache)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
