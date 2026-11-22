"""Replay every archived candidate and binding target against retained stock assembly."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from aha_binding_choices import choices, order
from aha_bound_firmware import ARCHIVE, ROOT, require, run, symbols, verify_assembly_tools
from hw.engine.route_gate import read_stock_baseline


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def shortlist_forecast_prefix(previous, cap, mode):
    candidates = [{"build": row["build"], "formula": row["formula"], "merged": row[mode],
                   "predicted_integrated_lut4": row["forecast_integrated_lut4"]}
                  for row in previous["candidates"] if row["forecast_integrated_lut4"] is not None
                  and row[mode]["modeled_cycles_saved"] > 0]
    return [row["build"] for row in order(candidates, cap, bound=True)[:3]]


def replay(program, raw, work, cross, embench, observer, yosys):
    require(len(os.sched_getaffinity(0)) == 1 and not any(work.iterdir()), "Use an empty work directory and one CPU")
    verify_assembly_tools(cross, yosys)
    study = ROOT / "results/cpu-node-pace"
    pins = json.loads((study / "semantic-reuse/aha-firmware.json").read_bytes())["tool_sha256"]
    require(digest(observer) == pins["observer"], "Wrong stock observer")
    applications = sorted(p for p in raw.glob("*.s") if p.stem not in {"embench-hooks", "main", "beebsc"})
    application, = applications

    receipt = raw / "stock-input.json"
    stock = json.loads(receipt.read_bytes())
    archive = read_stock_baseline(ROOT / "hw/results/baseline.csv", program)
    previous = json.loads((study / "early-capture/transfer" / f"{program}.json").read_bytes())
    require(all(previous[k] == v for k, v in stock.items()), "Stock receipt differs from published transfer")
    labels, _ = symbols(raw / "stock-pico.elf", str(cross / "riscv-none-elf-"))
    trace = work / "stock.pcs"
    cpu = json.loads(run(observer, raw / "stock-pico.bin", *(hex(labels[k]) for k in
                         ("tohost", "instret_start", "instret_stop")), "100000000", trace))
    require(cpu == stock["stock_cpu"] and cpu["window_cycles"] == int(archive["cycles"])
            and cpu["instret"] == int(archive["instret"]) and digest(trace) == stock["stock_roi_pcs_sha256"],
            "Stock CPU measurement or ordered ROI trace differs")

    replays = []
    for early, mode in ((False, "ordinary"), (True, "early")):
        out = work / mode
        out.mkdir()
        replays.append(choices(raw, out, cross, embench, yosys, receipt, program=program,
                               application=application.stem, early_input_capture=early,
                               site_detail=early, full_pool=True))
    before, after = replays
    require(before["unresolved_binding_proofs"] == after["unresolved_binding_proofs"],
            "Binding proof coverage changed across placement modes")
    shortlisted = {c["build"] for c in previous["candidates"]}
    inventory = []
    for old, new in zip(before["candidates"], after["candidates"], strict=True):
        require(old["candidate_id"] == new["candidate_id"] and old["proved_targets"] == new["proved_targets"],
                "Candidate pools differ")
        require(old["byte_identical_marked_stock"] and new["byte_identical_marked_stock"],
                "Marked stock identity checks incomplete")
        status = None
        if not new["original_executed_sites"] and new["executed_sites"]:
            direct = new["executed_sites_by_logical_formula"].get(new["formula"], 0)
            status = ("direct_and_bound" if direct < new["executed_sites"] else "direct") if direct else "bound"
        evidence = {key: new[key] for key in ("build", "candidate_id", "formula", "finder_rank", "size",
                    "original_executed_sites", "original", "predicted_integrated_lut4", "proved_targets")}
        evidence.update(in_original_shortlist=new["build"] in shortlisted, original_zero_to_early=status,
                        byte_identical_marked_stock_in_both_modes=True)
        for mode, row in (("ordinary", old), ("early", new)):
            evidence[mode] = {**row["merged"], **{key: row[key] for key in
                              ("static_sites", "executed_sites", "executed_sites_by_logical_formula")}}
        evidence["capture_sites"] = new["capture_sites"]
        inventory.append(evidence)

    decisions = []
    for historical in previous["decisions"]:
        cap = historical["cap"]
        decision = {"cap": cap, "shortlist_ordinary": historical["current_requests"],
                    "shortlist_early": historical["capture_requests"]}
        for name, replayed in (("full_ordinary", before), ("full_early", after)):
            ordered = [c for c in order(replayed["candidates"], cap, bound=True)
                       if c["merged"]["modeled_cycles_saved"] > 0]
            decision[name + "_forecast_only"] = [c["build"] for c in ordered
                                                  if c["predicted_integrated_lut4"] is not None][:3]
            decision[name + "_optimistic_unknown"] = [c["build"] for c in ordered[:3]]
        decision.update(shortlist_ordinary_forecast_only=shortlist_forecast_prefix(previous, cap, "before"),
                        shortlist_early_forecast_only=shortlist_forecast_prefix(previous, cap, "after"))
        decisions.append(decision)
    return {**stock, "configuration": ARCHIVE.CONFIG,
            "model_source": after["model_source"], "held_out_median_offset": after["held_out_median_offset"],
            "retained_source_sha256": {p.name: digest(p) for p in
                                       [*sorted(raw.glob("*.s")), raw / "pico-startup.o", raw / "stock-pico.elf"]},
            "unresolved_binding_proofs": after["unresolved_binding_proofs"], "candidates": inventory,
            "decisions": decisions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", required=True)
    for key in ("raw", "work", "cross", "embench", "observer", "yosys"):
        parser.add_argument("--" + key, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(replay(**vars(parser.parse_args())), indent=1, allow_nan=False))
