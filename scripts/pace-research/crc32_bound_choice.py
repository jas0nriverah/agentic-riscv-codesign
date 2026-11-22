"""Check the full-pool CRC32 area decision and the zero-port condition on its tied cores."""

import argparse
import json
from pathlib import Path
from struct import iter_unpack
import subprocess

from aha_binding_choices import order
from aha_bound_firmware import ARCHIVE, FLAGS, ROOT, require, run, symbols, verify_assembly_tools
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.rewrite import write
from prove_aha_engine import archived_source, generate
from stock_double import linked_layout

SIMPLE = "8157fa297620"
ADDER = "6b4e8e1755a7"
SMALL = "094e75b73f62"
EARLIER = "07d32f3e5d3eb78efdff020b9bf20faaee94bcd0"
REVISIONS = {SIMPLE: "ca721229e7f584d0d6704a07c9288e8be343fb41", ADDER: EARLIER, SMALL: EARLIER}
STUDY = ROOT / "results/cpu-node-pace/open-inventory"
MIXED = ROOT / "results/cpu-node-pace/retained-crc32-mixed-rank.json"
MITER = """
module miter(input clk,resetn,valid, input [31:0] insn,rs1,rs2,
             output contract,same_state,same_outputs,ok);
    wire [31:0] a_rd,b_rd,a_result,b_result;
    wire [2:0] a_ack,b_ack;
    wire a_active,b_active;
    multiply a(.clk(clk), .resetn(resetn), .valid(valid), .insn(insn), .rs1(rs1), .rs2(rs2),
        .wr(a_ack[0]), .wait_req(a_ack[1]), .ready(a_ack[2]), .rd(a_rd), .active(a_active), .result(a_result));
    multiply_add b(.clk(clk), .resetn(resetn), .valid(valid), .insn(insn), .rs1(rs1), .rs2(rs2),
        .wr(b_ack[0]), .wait_req(b_ack[1]), .ready(b_ack[2]), .rd(b_rd), .active(b_active), .result(b_result));
    assign contract = !valid || (insn & 32'hfe00707f) != 32'h0400000b || rs2 == 0;
    assign same_state = {a_result,a_active} == {b_result,b_active};
    assign same_outputs = {a_rd,a_ack} == {b_rd,b_ack};
    assign ok = same_state && same_outputs;
endmodule
"""


def proof(work, yosys):
    commands, receipts = [], {}
    for core, module in ((SIMPLE, "multiply"), (ADDER, "multiply_add")):
        receipts[core] = generate(work / module, core, REVISIONS[core], program="crc32", allow_mul=True)
        commands += [f"read_verilog {module}/engine.v", "hierarchy -top pcpi_engine", "proc",
                     "expose pcpi_engine/w:active pcpi_engine/w:result", "flatten",
                     f"rename pcpi_engine {module}", f"design -stash {module}"]
    commands.extend(f"design -copy-from {module} {module}" for module in ("multiply", "multiply_add"))
    (work / "miter.v").write_text(MITER)
    commands += ["read_verilog miter.v", "prep -top miter -flatten",
                 "sat -verify -seq 2 -set contract 1 -set-at 1 resetn 0 -prove ok 1 -prove-skip 1",
                 "sat -verify -seq 1 -set contract 1 -set-at 1 same_state 1 -prove same_outputs 1",
                 "sat -verify -seq 2 -set contract 1 -set-at 1 same_state 1 -prove ok 1 -prove-skip 1",
                 "sat -falsify -seq 2 -set-at 1 same_state 1 -prove ok 1 -prove-skip 1"]
    (work / "verify.ys").write_text("\n".join(commands) + "\n")
    subprocess.run([yosys, "-Q", "-q", "-s", "verify.ys"], cwd=work, check=True, timeout=40)
    return {"cores": receipts, "reset_outputs_and_next_state_proved": True,
            "without_zero_operand_counterexample": True, "contract": "Recognized valid custom operations receive rs2=0."}


def prefixes(table, points):
    result = []
    for c in table["candidates"]:
        if c["early"]["modeled_cycles_saved"] > 0:
            result.append(dict(formula=c["formula"], build=c["build"], merged=c["early"],
                               predicted_integrated_lut4=points.get(c["candidate_id"])))
    return {str(cap): [c["build"] for c in order(result, cap, bound=True)[:3]] for cap in ARCHIVE.CAPS}


def wrapper(work, version, yosys):
    top = archived_source(version, "hw/rtl/core_top.v")
    (work / "top.v").write_bytes(top)
    subprocess.run([yosys, "-Q", "-q", "-p",
                    "read_verilog top.v; chparam -set FUSED 2 core_top; hierarchy -top core_top; write_json top.json"],
                   cwd=work, check=True, timeout=20)
    m = json.loads((work / "top.json").read_bytes())["modules"]["core_top"]
    ports = m["ports"]
    cells = {k: {x: c[x] for x in ("type", "parameters", "connections")} for k, c in m["cells"].items()}
    require(any(c["type"] == "picorv32" and int(c["parameters"]["ENABLE_FAST_MUL"], 2) == 0
                for c in cells.values()), "Sequential multiplier configuration not verified")
    return {"ports": ports, "cells": cells}, ARCHIVE.digest(top)


def audit(args):
    require(not any(args.work.iterdir()), "Use empty scratch")
    verify_assembly_tools(args.cross, args.yosys)
    data = json.loads((STUDY / "crc32.json").read_bytes())
    for name, digest in data["retained_source_sha256"].items():
        require(ARCHIVE.digest((args.raw / name).read_bytes()) == digest, f"Unmatched stock source {name}")
    by_id = {c["build"]: c for c in data["candidates"]}
    mixed_bytes = MIXED.read_bytes()
    mixed = json.loads(mixed_bytes)
    provenance = mixed["point_provenance"]
    fields = ("benchmark", "candidate_id", "formula")
    requests = [{k: r[k] for k in fields} for r in provenance["diagnostics"]]
    require(ARCHIVE.digest(json.dumps(requests).encode()) == provenance["request_sha256"],
            "Different frozen inference requests")
    offset = data["held_out_median_offset"]
    require(offset == mixed["integrated_offset"], "Different held-out offset")
    expected = {c["candidate_id"]: c["formula"] for c in by_id.values()}
    pts = {}
    for r in mixed["point_provenance"]["diagnostics"]:
        ident = r["candidate_id"]
        require(ident not in pts and expected[ident] == r["formula"] and r["benchmark"] == "crc32",
                "Frozen point identity mismatch")
        pts[ident] = r["diagnostic_isolated_lut4"] + offset
    require(expected.keys() == pts.keys(), "Incomplete mixed-base inputs")
    ranks = {"resource_ridge": prefixes(data, {i["candidate_id"]: i["predicted_integrated_lut4"] for i in by_id.values()}),
             "mixed_base217": prefixes(data, pts)}
    prefix = str(args.cross / "riscv-none-elf-")
    files = [str(args.raw / (n + ".s")) for n in ("embench-hooks", "main", "beebsc", "crc_32")]
    binaries, cores = {}, {}
    for core in (SIMPLE, ADDER, SMALL):
        folder = args.work / core
        folder.mkdir()
        r = by_id[core]
        receipt = json.loads(archived_source(REVISIONS[core], f"hw/engine/results/builds/{core}.json"))
        sites, edits, _ = rewrite_bound(files, receipt, r["proved_targets"], str(folder), prefix, FLAGS,
                                        early_input_capture=True, yosys=args.yosys)
        for f in files:
            write(f, folder, edits)
        def link(role):
            elf = folder / (role + ".elf")
            run(prefix + "gcc", *FLAGS, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
                args.raw / "pico-startup.o", *[folder / (Path(f).stem + "." + role + ".s") for f in files],
                "-lm", "-o", elf)
            flat = folder / (role + ".bin")
            run(prefix + "objcopy", "-O", "binary", elf, flat)
            return elf, flat.read_bytes()
        marked, stock = link("marked")
        require(ARCHIVE.digest(stock) == data["stock_flat_sha256"], "Marked binary differs from stock")
        labels = symbols(marked, prefix)[0]
        [site] = [s for s in sites if s["status"] == "fused"]
        pcs = [hex(labels[label]) for label in site["labels"]]
        if core != ADDER:
            [prior] = [s for s in receipt["programs"]["crc32"]["sites"] if s["status"] == "fused"]
            require(pcs == prior["pcs"] and site["original"] == prior["original"]
                    and site["fused"] == prior["fused"] and site["placed_line"] == prior["placed_line"]
                    and prior["runs"] == r["early"]["executions"], "Original placement not reproduced")
        elf, flat = link("fused")
        section = linked_layout(elf, prefix + "readelf")[0]
        words = [(0x80000000 + i*4, w) for i,(w,) in enumerate(iter_unpack("<I", flat[:section["size"]]))
                 if w & 0x7f == 0x0b]
        mask = 0xfe00707f if core == SMALL else 0xfff0707f
        require(len(words) == 1 and words[0][1] & mask == 0x0400000b, "Custom opcode or operands not matched")
        binaries[core] = flat
        cores[core] = {"integrated_delta": receipt["luts"]["delta"], "median_mhz": receipt["fmax_mhz"]["median"],
                       "historical_original_cycles": receipt["programs"]["crc32"]["cycles"],
                       "historical_custom_active": bool(receipt["programs"]["crc32"]["instret_saved"]),
                       "fused_flat_sha256": ARCHIVE.digest(flat), "custom_words": [list(map(hex, w)) for w in words],
                       "marked_source_pcs": pcs, "original_score": next(row["speedup"] for row in receipt["rows"]
                                                                        if row["benchmark"] == "crc32"),
                       "early_fusions": r["early"]["executions"], "resource_ridge_point": r["predicted_integrated_lut4"],
                       "base217_point": pts[r["candidate_id"]]}
    require(binaries[SIMPLE] == binaries[ADDER], "Fused images differ")
    formal = proof(args.work, args.yosys)
    source_equal = {}
    wrappers = [wrapper(args.work, REVISIONS[core], args.yosys) for core in (SIMPLE, ADDER)]
    require(wrappers[0][0] == wrappers[1][0], "Elaborated CPU, PCPI ports or parameters differ")
    for name in ("hw/rtl/picorv32.v", "hw/sim/core_sim.cpp"):
        a, b = [archived_source(REVISIONS[core], name) for core in (SIMPLE, ADDER)]
        require(a == b, f"Different archived core context {name}")
        source_equal[name] = ARCHIVE.digest(a)
    ref = json.loads(archived_source(REVISIONS[SIMPLE], f"hw/engine/results/builds/{SIMPLE}.json"))
    row = next(r for r in ref["rows"] if r["benchmark"] == "crc32")
    alt = json.loads(archived_source(REVISIONS[ADDER], f"hw/engine/results/builds/{ADDER}.json"))
    ratio = row["baseline_period_ns"] / alt["period_rule"]["candidate_period_ns"]
    return {"program": "crc32", "stock_flat_sha256": data["stock_flat_sha256"], "cores": cores,
            "ranks": ranks, "same_archived_cpu_and_simulator_sources": source_equal, "proof": formal,
            "base217_provenance": {"receipt_sha256": ARCHIVE.digest(mixed_bytes), "model": provenance["model"],
                                   "request_sha256": provenance["request_sha256"], "offset": offset,
                                   "release_cache_hits": mixed["cache_hits"],
                                   "formula_fit_overlaps": sum(bool(r["exact_fit_formula_indices"])
                                                               for r in mixed["fit_overlap"])},
            "top_source_sha256": {core: w[1] for core,w in zip((SIMPLE, ADDER), wrappers)},
            "identical_elaborated_wrapper_sha256": ARCHIVE.digest(json.dumps(wrappers[0][0], sort_keys=True).encode()),
            "historical_multiply_score": row["speedup"], "inferred_rebound_cycles": row["candidate_cycles"],
            "inferred_rebound_score": row["baseline_cycles"] / row["candidate_cycles"] * ratio,
            "measured_rebound_cycles": None, "new_integrated_builds": 0}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("work", "raw", "cross", "yosys"):
        p.add_argument("--"+field, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(audit(p.parse_args()), indent=2, allow_nan=False))
