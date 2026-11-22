"""Check archived Embench dynamic finder sites against a fresh stock link.

Uses the unmodified PACE assembly rewriter and an existing stock simulator.
Each linked marked image must match stock bytes. The default checks archived occurrences; without an observer, unmatched static
sites retain unknown counts. Local-site mode verifies fresh placements when
absolute library PCs differ across link environments.
Optionally relinks a stock observer against existing compiled objects. No
Spike execution, custom simulation, synthesis or routing is dispatched.
"""

import argparse
import csv
import gzip
import hashlib
import json
import lzma
import re
import subprocess
import sys
from array import array
from collections import Counter
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "hw/engine"), str(ROOT / "src")]
import asmscan
import placeability
from rewrite import rewrite, write

import candidates as finder

REV = "b64716a2b94b332fdbced677869620bb949c073d"
HISTORICAL = "results/2026-10-13-prospective/final"
PROGRAMS = ("picojpeg", "sglib-combined")
FLAGS = [
    "-march=rv32im",
    "-mabi=ilp32",
    "-O2",
    "-std=gnu17",
    "-DCPU_MHZ=1",
    "-DWARMUP_HEAT=1",
]


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_read(path):
    return subprocess.check_output(
        ["git", "show", f"{REV}:{HISTORICAL}/{path}"], cwd=ROOT, timeout=20
    )


def match_occurrences(records, program):
    starts = {
        int(site["blockStart"], 16)
        for record in records
        for site in record["occurrences"]
    }
    blocks = {block[0]: block for block in finder.findBlocks(program, starts)}
    result = {}
    for record in records:
        formula = record["formula"]
        checked(formula not in result, f"Duplicate formula: {formula}")
        matches = {}
        for site in record["occurrences"]:
            pcs = tuple(int(pc, 16) for pc in site["pcs"])
            block = blocks[int(site["blockStart"], 16)]
            members = frozenset(block.index(pc) for pc in pcs)
            sources = finder.findSources(block, program)
            checked(
                pcs == tuple(sorted(set(pcs))) and len(pcs) == site["size"],
                f"Malformed PCs for {formula}",
            )
            checked(
                finder.describe(members, block, program, sources) == formula,
                f"Formula differs at {pcs}: {formula}",
            )
            checked(
                sorted({program[pc]["symbol"] for pc in pcs} - {None})
                == site["symbols"],
                f"Symbol differs at {pcs}: {formula}",
            )
            checked(
                pcs not in matches and site["blockRuns"] > 0,
                f"Invalid trace occurrence for {formula}",
            )
            matches[pcs] = site["blockRuns"]
        checked(
            len(matches) == record["places"]
            and sum(matches.values()) == record["runs"],
            f"Site totals differ for {formula}",
        )
        checked(
            (record["size"] - 1) * record["runs"] == record["saved"],
            f"Finder saved differs for {formula}",
        )
        result[formula] = matches
    return result


def observe_stock(run, work, model, include, sim_args, expected, program, records, *, local_sites=False):
    """Relink a host observer against the existing, unmodified stock model objects."""
    source = (ROOT / "hw/sim/core_sim.cpp").read_text()
    source = source.replace(
        '#include "Vcore_top.h"',
        '#include "Vcore_top.h"\n#include "Vcore_top___024root.h"',
    )
    source = source.replace("argc != 6", "argc != 7")
    source = source.replace(
        "    Vcore_top dut;",
        """    FILE *trace = std::fopen(argv[6], "wb");
    if (!trace) return 4;
    unsigned markers = 0;
    Vcore_top dut;""",
    )
    edge = "        dut.clk = 1; dut.eval();"
    checked(source.count(edge) == 1, "Stock harness edge differs")
    source = source.replace(
        edge,
        """        auto count_before = dut.rootp->core_top__DOT__cpu__DOT__count_instr;
        dut.clk = 1; dut.eval();
        if (dut.resetn && dut.rootp->core_top__DOT__cpu__DOT__count_instr != count_before) {
            uint32_t pc = dut.rootp->core_top__DOT__cpu__DOT__reg_pc;
            uint32_t offset = pc - RAM_BASE;
            if (offset > RAM_SIZE - 4 || (offset & 3)) return 5;
            uint32_t insn = 0;
            for (unsigned byte = 0; byte < 4; ++byte)
                insn |= uint32_t(ram[offset + byte]) << (8 * byte);
            if ((insn & 0xfffff07fU) == 0xc0202073U)
                ++markers;
            else if (markers == 1 && std::fwrite(&pc, sizeof(pc), 1, trace) != 1)
                return 6;
        }""",
    )
    source = source.replace(
        "    auto word =",
        "    if (std::fclose(trace) || markers != 2) return 7;\n\n    auto word =",
    )
    harness = work / "stock-observer.cpp"
    harness.write_text(source)
    executable = work / "stock-observer"
    objects = [
        model / name
        for name in ("Vcore_top__ALL.a", "verilated.o", "verilated_threads.o")
    ]
    run(
        "g++",
        "-std=c++17",
        "-O2",
        "-I",
        model,
        "-I",
        include,
        "-I",
        include / "vltstd",
        harness,
        *objects,
        "-pthread",
        "-latomic",
        "-o",
        executable,
    )
    trace = work / "stock-window-pcs.u32"
    stock = json.loads(run(executable, *sim_args, trace))
    checked(stock == expected, "Observer changed the stock result")
    payload = trace.read_bytes()
    pcs = array("I")
    pcs.frombytes(payload)
    checked(
        sys.byteorder == "little" and pcs.itemsize == 4,
        "Observer PC format requires little-endian uint32",
    )
    checked(
        len(pcs) == expected["instret"] - 1, "Stock PC trace and instret window differ"
    )
    runs = Counter(pcs)
    starts = {pc for i, pc in enumerate(pcs) if i and pc != pcs[i - 1] + 4}
    starts.update((pcs[0], pcs[-1] + 4))
    generated = finder.extractCandidates(program, runs, starts, 4)
    if not local_sites:
        checked(
            generated == records,
            "Full stock observer trace differs from archived finder records",
        )
    summary = {
        "stock": stock,
        "roi_pcs_sha256": sha(payload),
        "roi_pcs_bytes": len(payload),
        "retired_instructions_between_markers": len(pcs),
        "distinct_executed_pcs": len(runs),
        "observer_executable_sha256": sha(executable.read_bytes()),
        "observer_source_sha256": sha(source.encode()),
        "stock_link_inputs_sha256": {p.name: sha(p.read_bytes()) for p in objects},
        "reproduced_all_archived_finder_records": generated == records,
    }
    return runs, summary, generated


def formula_comparison(historical, local):
    old = {row["formula"]: row for row in historical}
    new = {row["formula"]: row for row in local}
    shared = old.keys() & new.keys()
    counts = ("size", "places", "runs", "saved")
    return {
        "historical": len(old), "local": len(new), "shared": len(shared),
        "changed_size_or_counts": sorted(
            formula for formula in shared
            if any(old[formula][name] != new[formula][name] for name in counts)
        ),
        "historic_only": sorted(old.keys() - new.keys()),
        "local_only": sorted(new.keys() - old.keys()),
        "identical_absolute_occurrence_records": sum(
            old[formula]["occurrences"] == new[formula]["occurrences"] for formula in shared
        ),
    }


def collect(
    work, embench, prefix, simulator, output, program, model=None, include=None, *, local_sites=False
):
    started = monotonic()
    work.mkdir()
    history = json.loads(git_read("benchmarks.json"))
    header = next(row for row in history["benchmarks"] if row["benchmark"] == program)
    candidate_bytes = git_read(f"candidates/{program}.json")
    records = json.loads(candidate_bytes)
    checked(
        sha(candidate_bytes) == header["candidate_sha256"]
        and len(records) == header["candidate_count"],
        "Archived finder inventory changed",
    )
    checked(
        history["compiler_flags"] == FLAGS
        and header["max_size"] == 4
        and header["validated"],
        "Historical inputs differ from the recorded trace configuration",
    )
    expected_sources = (
        history["support_source_sha256"]
        | header["sources"]
        | {
            name: digest
            for name, digest in history["benchmark_header_sha256"].items()
            if f"/{program}/" in name
        }
    )
    for name, digest in expected_sources.items():
        path = (
            embench / name.removeprefix("benchmarks/embench/")
            if name.startswith("benchmarks/embench/")
            else ROOT / name
        )
        checked(sha(path.read_bytes()) == digest, f"Source changed: {name}")
    environment = json.loads(
        (ROOT / "results/pace-cycle-selection/native/environment.json").read_text()
    )
    for name in (
        "hw/rtl/core_top.v",
        "hw/rtl/picorv32.v",
        "hw/sim/core_sim.cpp",
        "hw/engine/placeability.py",
    ):
        checked(
            sha((ROOT / name).read_bytes()) == environment["work_hashes"][name],
            f"PACE input changed: {name}",
        )
    expected_tools = environment["tools"]
    for name in ("gcc", "objcopy", "objdump", "nm"):
        key = (
            "xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-gcc"
            if name == "gcc"
            else f"riscv-none-elf-{name}"
        )
        checked(
            sha(Path(prefix + name).read_bytes()) == expected_tools[key]["sha256"],
            f"Tool changed: {name}",
        )

    def run(*args):
        return subprocess.check_output(args, cwd=work, timeout=90)

    gcc = prefix + "gcc"
    cflags = [*FLAGS, "-I", str(embench / "support")]
    ldflags = ["-nostartfiles", "-T", str(ROOT / "src/spike-setup/memory-layout.ld")]
    sources = [
        ROOT / "benchmarks/embench-hooks.c",
        embench / "support/main.c",
        embench / "support/beebsc.c",
        *(
            embench / name.removeprefix("benchmarks/embench/")
            for name in header["sources"]
        ),
    ]

    def link(startup, inputs, name):
        elf = work / f"{name}.elf"
        binary = work / f"{name}.bin"
        run(gcc, *cflags, *ldflags, ROOT / startup, *inputs, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, binary)
        return elf, binary.read_bytes()

    spike_elf, spike_bytes = link("src/spike-setup/startup.S", sources, "spike-stock")
    stock_elf, stock_bytes = link("hw/sw/startup.S", sources, "pace-stock")
    checked(len(spike_bytes) == len(stock_bytes), "Stock image lengths differ")
    differences = [
        i for i, (a, b) in enumerate(zip(spike_bytes, stock_bytes)) if a != b
    ]
    checked(
        differences == [8, 9, 10, 11]
        and spike_bytes[8:12] == bytes.fromhex("73905230")
        and stock_bytes[8:12] == bytes.fromhex("13000000"),
        "Spike/PicoRV32 image difference extends outside the mtvec-to-nop startup patch",
    )
    symbols, _ = placeability.symbols(stock_elf, prefix)
    sim_args = [
        work / "pace-stock.bin",
        *(hex(symbols[n]) for n in ("tohost", "instret_start", "instret_stop")),
        "400000000",
    ]
    stock = json.loads(run(simulator, *sim_args))
    checked(
        stock["error"] is None
        and stock["exit_word"] == 1
        and stock["window_cycles"] > 0,
        f"Unmodified {program} did not verify on stock",
    )
    checked(
        stock["instret"] == header["instret_delta"] == header["trace_instructions"] + 1,
        "Stock retire count differs from archived Spike trace",
    )

    code = finder.readProgram(spike_elf, prefix + "objdump")
    historical_records = records
    if not local_sites:
        archived = match_occurrences(records, code)
    runs, observer, generated = (
        observe_stock(run, work, model, include, sim_args, stock, code, records,
                      local_sites=local_sites)
        if model
        else (None, None, None)
    )
    if local_sites:
        records = generated
        archived = match_occurrences(records, code)
        (work / "local-candidates.json").write_text(json.dumps(records, indent=2) + "\n")
    assembly = []
    for source in sources:
        path = str(work / (source.stem + ".s"))
        run(gcc, *cflags, "-S", source, "-o", path)
        assembly.append(path)
    scanning = {
        path: asmscan.scan(path, str(work), prefix, cflags) for path in assembly
    }
    placement = []
    details = {}
    losses = {}
    for rank, record in enumerate(records, 1):
        formula, size = record["formula"], record["size"]
        plan = {
            "slots": [{"slot": 0, "funct3": 0, "formula": formula, "size": size}],
            "priority": [formula],
        }
        sites, edits, defined = rewrite(assembly, plan, str(work), prefix, cflags, scanning)
        for path in assembly:
            write(path, str(work), edits)
        marked = [work / f"{Path(path).stem}.marked.s" for path in assembly]
        marked_elf, marked_bytes = link("hw/sw/startup.S", marked, "marked")
        checked(
            marked_bytes == stock_bytes,
            f"Adding labels moved or changed stock bytes for {formula}",
        )
        labels, _ = placeability.symbols(marked_elf, prefix)
        executions = 0
        matched = []
        all_static = Counter()
        unknown = 0
        for site in sites:
            pcs = tuple(labels[label] for label in site["labels"])
            checked(
                site["root_line"] == site["lines"][-1],
                f"Unexpected root PC for {formula}",
            )
            finder_count = archived[formula].get(pcs)
            count = finder_count if runs is None else runs[pcs[-1]]
            if finder_count is not None:
                checked(count == finder_count, f"Observer and finder site counts differ for {formula}")
            if count:
                matched.append(
                    {
                        "pcs": [hex(pc) for pc in pcs],
                        "runs": count,
                        "status": site["status"],
                        ("local_finder_occurrence" if local_sites else "archived_occurrence"): finder_count is not None,
                        "function": site["function"],
                        "reasons": site["reasons"],
                    }
                )
            all_static[site["status"]] += 1
            if site["status"] == "fused":
                if count is None:
                    unknown += 1
                else:
                    executions += count
        found = sum(site["status"] == "fused" for site in matched)
        placement.append(
            {
                "program": program,
                "rank": rank,
                "formula": formula,
                "size": size,
                "finder_saved": record["saved"],
                "finder_sites": record["places"],
                "placeable_sites": all_static["fused"],
                "placeable_sites_executed": found,
                "placeable_saved": executions * (size - 1),
                "unmatched_static_legal_sites_with_unknown_runs": unknown,
            }
        )
        if matched:
            details[formula] = matched
        if local_sites:
            by_pcs = {tuple(int(pc, 16) for pc in site["pcs"]): site for site in matched}
            for occurrence in record["occurrences"]:
                pcs = tuple(int(pc, 16) for pc in occurrence["pcs"])
                site = by_pcs.get(pcs)
                if site and site["status"] == "fused":
                    continue
                function = code[pcs[-1]]["symbol"]
                if site:
                    reasons = [re.sub(r"line \d+", "line N", reason) for reason in site["reasons"]]
                    reason = "; ".join(reasons)
                elif function not in defined:
                    reason = "library code outside the assembly rewrite scope"
                else:
                    reason = "application site did not match the rewriter"
                row = losses.setdefault(reason, {"sites": 0, "dynamic_memberships": 0,
                                                  "finder_instruction_savings": 0, "functions": set()})
                row["sites"] += 1
                row["dynamic_memberships"] += occurrence["blockRuns"]
                row["finder_instruction_savings"] += occurrence["blockRuns"] * (size - 1)
                row["functions"].add(function)

    output.mkdir()
    with (output / f"{program}-placement.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(placement[0]))
        writer.writeheader()
        writer.writerows(placement)
    if observer is not None:
        payload = (work / "stock-window-pcs.u32").read_bytes()
        if local_sites:
            trace = output / f"{program}-stock-window-pcs.u32.xz"
            with lzma.open(trace, "xb", preset=3) as compressed:
                compressed.write(payload)
            observer["retained_trace_format"] = "xz (preset 3), little-endian uint32 PCs"
        else:
            trace = output / f"{program}-stock-window-pcs.u32.gz"
            with (
                trace.open("xb") as stream,
                gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed,
            ):
                compressed.write(payload)
        observer["retained_trace_file"] = trace.name
        observer["retained_trace_sha256"] = sha(trace.read_bytes())
    receipt = {
        "program": program,
        "config": "PicoRV32 ENABLE_MUL=1 ENABLE_DIV=1 FAST_MUL=0, stock FUSED=0",
        "historical_git_revision": REV,
        "embench_revision": history["embench_commit"],
        "flags": FLAGS,
        "stock": stock,
        "simulator_sha256": sha(simulator.read_bytes()),
        "sources": expected_sources,
        "stock_image_sha256": sha(stock_bytes),
        "spike_image_sha256": sha(spike_bytes),
        "startup_difference_byte_offsets": differences,
        "archived_finder_sha256": sha(candidate_bytes),
        "trace_occurrence_rows": sum(len(sites) for sites in archived.values()),
        "archived_spike_trace": {
            k: header[k]
            for k in (
                "trace_sha256",
                "trace_bytes",
                "instret_delta",
                "trace_instructions",
                "validated",
            )
        },
        "placement_sha256": sha((output / f"{program}-placement.csv").read_bytes()),
        "linked_marked_images_byte_equal": len(placement),
        "verified_placement_detail": details,
        "count_basis": (
            "Full stock PicoRV32 instruction PC counts after the CSR window matched to marked images"
            if observer
            else "Archived Spike occurrences matched by exact formula and member PCs"
        ),
        "unmatched_static_legal_sites_have_unknown_runs": observer is None,
        "stock_observer": observer,
        "fresh_full_spike_trace_executed": False,
        "wall_seconds": monotonic() - started,
    }
    if local_sites:
        (output / f"{program}-local-candidates.json").write_bytes(
            (work / "local-candidates.json").read_bytes()
        )
        receipt["local_candidate_source"] = "fresh stock observer, max-size four; no historical PC identity assumed"
        receipt["historical_to_local_formulas"] = formula_comparison(historical_records, records)
        receipt["local_placement_losses"] = {
            reason: {**row, "functions": sorted(row["functions"], key=str)}
            for reason, row in losses.items()
        }
    (output / f"{program}-stock-and-sites.json").write_text(
        json.dumps(receipt, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", choices=(*PROGRAMS, "cubic"), default="picojpeg")
    parser.add_argument("--work", type=Path, required=True, help="Fresh work directory")
    parser.add_argument(
        "--embench", type=Path, required=True, help="Pinned Embench source"
    )
    parser.add_argument(
        "--prefix",
        required=True,
        help="Absolute cross-compiler prefix including trailing dash",
    )
    parser.add_argument(
        "--simulator", type=Path, required=True, help="Existing stock Vcore_top binary"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="Fresh output directory"
    )
    parser.add_argument(
        "--stock-model-directory",
        type=Path,
        help="Existing compiled stock model objects",
    )
    parser.add_argument(
        "--verilator-include",
        type=Path,
        help="Headers used to compile the existing stock model",
    )
    parser.add_argument("--local-sites", action="store_true",
                        help="Use fresh observer extraction when archived library PCs differ")
    args = parser.parse_args()
    if bool(args.stock_model_directory) != bool(args.verilator_include):
        parser.error(
            "Provide both stock model and Verilator headers to collect a complete stock trace"
        )
    if args.local_sites and not args.stock_model_directory:
        parser.error("--local-sites requires a complete stock observer")
    collect(
        args.work.resolve(),
        args.embench.resolve(),
        args.prefix,
        args.simulator.resolve(),
        args.output.resolve(),
        args.program,
        args.stock_model_directory,
        args.verilator_include,
        local_sites=args.local_sites,
    )
