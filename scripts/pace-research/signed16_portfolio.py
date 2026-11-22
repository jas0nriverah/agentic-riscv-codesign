"""Rank physical signed-16 implementations for a strict improvement on both programs."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as cycle

RESULTS = ROOT / "results/cpu-node-pace"
TARGETS = {"edn", "matmult-int"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def joint_offsets(formula, headroom):
    rows = cycle.archive.rows(cycle.archive.RESULTS / "placeability.csv")
    excluded = {r["formula"] for r in rows if r["program"] in TARGETS}
    excluded.update(r["formula"] for r in headroom["ordinary_singletons"])
    excluded.add(formula)
    sweep = cycle.archive.rows(cycle.archive.RESULTS / "sweep-top10-placeable.csv")
    other = [r for r in sweep if r["program"] not in TARGETS]
    offset, support = cycle.overhead_fold("edn", excluded, other, cycle.isolated_training_labels())
    require(offset is not None, "No comparable calibration cores")
    offsets = sorted(r["integrated_lut4_delta"] - r["isolated_measured_lut4"] for r in support)
    return offset, offsets, sorted(r["build"] for r in support)


def prioritize(cap, implementations, offset, workloads):
    """Pick one shared implementation by the stock-clock ceiling of the worse workload."""
    feasible = []
    for name, implementation in implementations.items():
        if implementation["lut4"] + offset > cap:
            continue
        ratios = []
        for workload in workloads.values():
            cycles = workload["matched_stock_cycles"] - workload["certified_runs"] * (
                40 - implementation["service_cycles"])
            ratios.append(cycles / workload["best_software_cycles"])
        if max(ratios) < 1:
            feasible.append((max(ratios), name))
    return min(feasible)[1] if feasible else None


def analyze():
    sources = {}

    def receipt(name):
        path = RESULTS / (name + ".json")
        sources[name] = digest(path)
        return json.loads(path.read_bytes())

    n, s = "narrow-multiply/", "software/"
    headroom = receipt(n + "headroom")
    witness = receipt(n + "serial-lut-witness")
    model, = receipt(n + "model")["diagnostics"]
    require(witness["netlist_sha256"] == headroom["serial_unit_netlist_sha256"]
            and witness["cell_counts"] == headroom["serial"]["standalone_cells"]
            and model["diagnostic_isolated_lut4"] == headroom["combinational"]["frozen_isolated_point"],
            "Area evidence differs from the frozen screen")
    implementations = {
        "combinational": dict(lut4=model["diagnostic_isolated_lut4"], service_cycles=5,
                              descriptor_sha256=model["descriptor_sha256"]),
        "serial": dict(lut4=witness["cell_counts"]["SB_LUT4"], service_cycles=21,
                       standalone_ff=witness["cell_counts"]["SB_DFF"], netlist_sha256=witness["netlist_sha256"]),
    }
    offset, offsets, builds = joint_offsets(model["formula"], headroom)
    fir = receipt(s + "edn-fir-unroll")["variants"]["unrolled"]
    two = receipt(s + "matmult-two-column")["rows"]["blocked"]
    edn = receipt(s + "edn-fir-serial-spike")
    mat = receipt(s + "matmult-serial-spike")
    require(edn["encoding"] == mat["encoding"] and
            edn["provenance"]["extension_sha256"] == mat["provenance"]["edn_extension_sha256"]
            and edn["unchanged_outside_certified_words"] and mat["all_other_firmware_bytes_equal"],
            "The functional receipts must cover the same instruction and exact patches")
    require(set(fir["certified_sites"]) == {r["pc"] for r in edn["sites"]}
            and {r["pc"] for r in mat["sites"]} == {"0x8000029c", "0x800002a0"},
            "Mismatch with the certified firmware sites")

    workloads = {}
    for name, stock, spike, flat, hits, proof in (
        ("edn", fir, edn, fir["pico_flat_sha256"], edn["custom_executions_by_phase"]["roi"],
         "linked CFG signed-width proof on FIR-unrolled EDN"),
        ("matmult-int", two, mat, two["stock_flat_sha256"], mat["timed_multiplications"],
         "private two-column kernel with bounded generated matrices and disjoint buffers"),
    ):
        is_fir = name == "edn"
        prefix = "unrolled" if is_fir else "blocked"
        evidence = s + ("edn-fir-unroll" if is_fir else "matmult-two-column")
        receipt_key = "unrolled_software_receipt_sha256" if is_fir else "blocked_receipt_sha256"
        cycles = stock["stock_cpu"]["window_cycles"]
        require(spike["provenance"][receipt_key] == sources[evidence] and
                spike["provenance"][prefix + "_pico_flat_sha256"] == flat and
                spike["common_timed_pcs_sha256"] == stock["pico_roi_pcs_sha256" if is_fir else "stock_roi_pcs_sha256"]
                and sum(r["executions_by_phase"]["roi"] if is_fir else r["timed_executions"]
                        for r in spike["sites"]) == hits and spike["tohost_exit_word"] == 1,
                "Unmatched firmware, trace or timed products")
        workloads[name] = dict(proof=proof, matched_stock_flat_sha256=flat,
                               patched_flat_sha256=spike["provenance"]["patched_pico_flat_sha256"],
                               certified_sites=len(spike["sites"]), certified_runs=hits, matched_stock_cycles=cycles,
                               best_software_cycles=cycles, best_software_flat_sha256=flat)

    four_name = s + "matmult-four-column"
    four = receipt(four_name)
    w = workloads["matmult-int"]
    two_check, challenger = four["rows"]["2"], four["rows"]["4"]
    observed = challenger["stock_cpu"]
    require(two_check["stock_flat_sha256"] == w["matched_stock_flat_sha256"]
            and two_check["stock_cpu"] == two["stock_cpu"] and observed["exit_word"] == 1
            and observed["error"] is None and four["added_lut4"] == 0
            and challenger["spike"]["matrices_sha256"] == two["spike"]["matrices_sha256"]
            and four["selected_columns"] == (4 if observed["window_cycles"] < w["matched_stock_cycles"] else 2),
            "Four-column comparison lacks a matched, verified software control")
    if four["selected_columns"] == 4:
        w.update(best_software_cycles=observed["window_cycles"],
                 best_software_flat_sha256=challenger["stock_flat_sha256"])

    for w in workloads.values():
        w["projected_serial_cycles"] = w["matched_stock_cycles"] - w["certified_runs"] * (
            40 - implementations["serial"]["service_cycles"])
        w["break_even_clock_vs_matched"] = w["projected_serial_cycles"] / w["matched_stock_cycles"]
        w["break_even_clock_vs_best_software"] = w["projected_serial_cycles"] / w["best_software_cycles"]
    four_serial = receipt(s + "matmult-four-column-serial")
    from measure_edn_serial import FOUR_SPIKE_SHA256
    require(sources[s + "matmult-four-column-serial"] == FOUR_SPIKE_SHA256
            and four_serial["reference_measurement_sha256"] == sources[four_name]
            and four_serial["stock_flat_sha256"] == challenger["stock_flat_sha256"]
            and four_serial["identical_ordered_commits_except_certified_words"]
            and four_serial["all_other_bytes_preserved"]
            and four_serial["timed_matrix_sha256"] == two["spike"]["matrices_sha256"],
            "Four-column replacements require the matched functional receipt")
    hits = sum(row["phases"]["roi"]["executions"] for row in four_serial["sites"])
    four_cycles = challenger["stock_cpu"]["window_cycles"] - hits * (40 - implementations["serial"]["service_cycles"])
    require(four_cycles == four_serial["projected_serial_pico_window_cycles"]
            and hits == challenger["spike"]["counts"]["products"], "Four-column service or site coverage differs")
    four_ratio = four_cycles / workloads["matmult-int"]["best_software_cycles"]
    faster_pair = dict(matmult_stock_flat_sha256=challenger["stock_flat_sha256"],
                       matmult_patched_flat_sha256=four_serial["patched_pico_flat_sha256"],
                       matmult_certified_sites=len(four_serial["sites"]), matmult_certified_runs=hits,
                       matmult_projected_serial_cycles=four_cycles, matmult_break_even_clock_ratio=four_ratio,
                       minimum_shared_clock_ratio_to_exceed_strictly=max(
                           four_ratio, workloads["edn"]["break_even_clock_vs_best_software"]),
                       additional_candidate_builds=0)
    scenarios = []
    for cap in cycle.archive.CAPS:
        comb = prioritize(cap, {"combinational": implementations["combinational"]}, offset, workloads)
        aware = prioritize(cap, implementations, offset, workloads)
        scenarios.append(dict(cap=cap, combinational_only_shared_request=comb, implementation_aware_shared_request=aware,
                              requested_candidate_builds=int(aware is not None),
                              historical_offsets_admitting_serial=sum(
                                  implementations["serial"]["lut4"] + v <= cap for v in offsets)))
    return dict(scope="First shared signed-16 request, among implementations with verified placements on both images. "
                      "Independent ordinary requests remain outside this shared pool.",
                formula=model["formula"], implementations=implementations, workloads=workloads,
                joint_offset_reference=dict(excluded_programs=sorted(TARGETS), median=offset, sorted_offsets=offsets,
                                           training_builds=builds, interpretation="Combinational integration offsets; "
                                           "coverage counts are sensitivity checks, not serial fit probabilities."),
                edn_matched_ordinary_comparison=dict(
                    best_formula=fir["ordinary_finder"]["best_cycle_saving_ceiling"]["formula"],
                    optimistic_ordinary_cycles=fir["stock_cpu"]["window_cycles"]
                    - fir["ordinary_finder"]["best_cycle_saving_ceiling"]["occurrence_savings_upper"]),
                existing_edn_request_by_cap=receipt(s + "edn-fir-decision")["unrolled_prebuild"]["one_build_request_by_cap"],
                deployment_effect="EDN already requests this implementation at the three fitting caps. "
                                  "Including the verified private Matmult image gives a second deployment test "
                                  "at zero marginal candidate builds. Candidate cycles and serial area are projections.",
                minimum_shared_clock_ratio_to_exceed_strictly=max(
                    w["break_even_clock_vs_best_software"] for w in workloads.values()),
                fir_and_four_column_option=faster_pair, scenarios=scenarios, physical_builds_spent=0, inputs_sha256=sources)


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2, allow_nan=False))
