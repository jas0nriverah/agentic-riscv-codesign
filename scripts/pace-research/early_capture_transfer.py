"""Replay ordinary and early source capture on the original stock program and ten physical requests."""

import argparse
import json
import os
from pathlib import Path
import re

from aha_binding_choices import choices, order
from aha_bound_firmware import ARCHIVE, FLAGS, ROOT, require, run, symbols, verify_assembly_tools
from hw.engine.route_gate import read_stock_baseline


def stock_input(program, work, cross, embench, observer):
    rules = (ROOT / "Makefile").read_text()
    source, = re.findall(rf"^SRC_{re.escape(program)}\s*:=\s*(\S+\.c)\s*$", rules, re.MULTILINE)
    sources = [ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c",
               embench / "support/beebsc.c", embench / "src" / source]
    cc = str(cross / "riscv-none-elf-")
    flags = [*FLAGS, "-I", str(embench / "support")]
    asm_files = []
    for src in sources:
        asm = work / (src.stem + ".s")
        run(cc + "gcc", *flags, "-S", src, "-o", asm)
        asm_files.append(asm)
    startup = work / "pico-startup.o"
    run(cc + "gcc", *flags, "-c", ROOT / "hw/sw/startup.S", "-o", startup)
    elf, flat = work / "stock-pico.elf", work / "stock-pico.bin"
    run(cc + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
        startup, *asm_files, "-lm", "-o", elf)
    run(cc + "objcopy", "-O", "binary", elf, flat)
    labels, _ = symbols(elf, cc)
    trace = work / "stock.pcs"
    measured = json.loads(run(observer, flat, *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                              "100000000", trace))
    stock = read_stock_baseline(ROOT / "hw/results/baseline.csv", program)
    require(measured["exit_word"] == 1 and measured["error"] is None and measured["instret"] == int(stock["instret"])
            and measured["window_cycles"] == int(stock["cycles"]), "Stock disagrees with archived baseline")
    identity = {"program": program, "stock_cpu": measured, "stock_flat_sha256": ARCHIVE.digest(flat.read_bytes()),
                "stock_roi_pcs_sha256": ARCHIVE.digest(trace.read_bytes())}
    path = work / "stock-input.json"
    path.write_text(json.dumps(identity))
    return sources[-1].stem, path, identity


def audit(program, work, cross, embench, observer, yosys):
    require(len(os.sched_getaffinity(0)) == 1 and not any(work.iterdir()), "Use an empty directory and one CPU")
    require(program in {r["benchmark"] for r in ARCHIVE.rows(ROOT / "hw/results/baseline.csv")}, "Unknown program")
    pins = json.loads((ROOT / "results/cpu-node-pace/semantic-reuse/aha-firmware.json").read_bytes())["tool_sha256"]
    verify_assembly_tools(cross, yosys)
    require(ARCHIVE.digest(observer.read_bytes()) == pins["observer"], "Wrong stock observer")
    application, path, identity = stock_input(program, work, cross, embench, observer)
    ranked = []
    for mode in ("current", "capture"):
        out = work / mode
        out.mkdir()
        result = choices(work, out, cross, embench, yosys, path, program=program, application=application,
                         early_input_capture=(mode == "capture"), site_detail=True)
        ranked.append(result["candidates"])
    before, after = ranked
    details = []
    for first, second in zip(before, after, strict=True):
        require(first["build"] == second["build"], "Unequal candidate pools")
        details.append({"build": first["build"], "formula": first["formula"],
                        "forecast_integrated_lut4": first["predicted_integrated_lut4"],
                        "before": first["merged"], "after": second["merged"], "capture_sites": second["capture_sites"]})
    partial = json.loads((ROOT / "results/cpu-node-pace/semantic-reuse/site-overlap.json").read_bytes())["by_program"]
    closed = {}
    for core, group in partial.get(program, {}).items():
        if group["executed_pc_coverage"] != "partial":
            continue
        row, = [r for r in before if r["build"] == core]
        missing, = [t for t in group["targets"] if t["known_executed_sites"] == 0]
        overlap = [r for r in row["overlapping_targets"] if r["formula"] == missing["target"]]
        # Check all archived standalone sites and dynamic retirement savings before claiming full overlap.
        overlapping_saved = sum(s["executions"] * (len(s["pcs"]) - 1) for s in overlap)
        closed[core] = {"formula": missing["target"], "standalone_executed_sites": missing["sites"],
                        "standalone_retired_saved": missing["saved"], "overlapping_sites": overlap,
                        "fully_subsumed": (len(overlap) == missing["sites"] and overlapping_saved == missing["saved"]
                                           and all(s["all_members_already_used"] for s in overlap))}
    decisions = []
    for cap in ARCHIVE.CAPS:
        a = order(before, cap, bound=True)
        b = order(after, cap, bound=True)
        decisions.append({"cap": cap, "current_requests": [r["build"] for r in a[:3]],
                          "capture_requests": [r["build"] for r in b[:3]]})
    return {"configuration": ARCHIVE.CONFIG, **identity, "decisions": decisions, "candidates": details,
            "previously_missing_overlap": closed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", required=True)
    for key in ("work", "cross", "embench", "observer", "yosys"):
        parser.add_argument("--" + key, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2, allow_nan=False))
