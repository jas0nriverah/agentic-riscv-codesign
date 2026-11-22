"""Measure a translation-unit boundary at fixed optimization level on stock PicoRV32."""

import argparse
import csv
from array import array
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from crc32_retained_placement import ARCHIVE, FLAGS, ROOT, require, rewrite, run, scan, selection, symbols, write
from src import candidates as finder


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def reference_indices():
    """Build the IEEE CRC-32 table and the independently specified Embench input stream."""
    table = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ (0xedb88320 if value & 1 else 0)
        table.append(value)
    state, crc = 0, 0xffffffff
    indices = bytearray()
    for _ in range(1024):
        state = (state * 1103515245 + 12345) & 0x7fffffff
        index = (crc ^ (state >> 16)) & 255
        indices.append(index)
        crc = table[index] ^ (crc >> 8)
    require(((~crc) & 0x7fff) == 11433, "Reference stream fails the Embench checksum")
    return bytes(indices) * 170


def check_trace(trace, table, expected):
    markers = []
    accesses = bytearray()
    mul_pcs = Counter()
    commit = re.compile(rb"^core\s+0:\s+3\s+0x([0-9a-f]+)\s+\(0x([0-9a-f]+)\)(.*)")
    address = re.compile(rb"\bmem 0x([0-9a-f]+)\b")
    for line in trace:
        match = commit.match(line)
        if not match:
            require(not line.startswith(b"core"), "Unrecognized Spike commit")
            continue
        pc, word, effects = match.groups()
        op = int(word, 16)
        if op & 0xfffff07f == 0xc0202073:
            dest = re.search(rb"x\d+\s+0x([0-9a-f]+)", effects)
            markers.append(int(dest[1], 16))
        elif len(markers) == 1:
            if op & 0xfe00707f == 0x02000033:  # RV32M mul
                mul_pcs[int(pc, 16)] += 1
            if op & 0x7f == 0x03:
                addr = int(address.search(effects)[1], 16)
                if table <= addr < table + 1024:
                    require((addr - table) % 4 == 0 and (op >> 12) & 7 == 2, "Unexpected table access")
                    accesses.append((addr - table) // 4)
    require(len(markers) == 2, "Wrong counter window")
    return {"spike_instret": markers[1] - markers[0], "table_reads": len(accesses),
            "ordered_table_indices_sha256": sha(accesses), "matches_reference_stream": accesses == expected,
            "multiply_pc_counts": {hex(pc): n for pc, n in sorted(mul_pcs.items())}}


def find_placements(program, work, prefix, flags, assembly, elf, image, trace, expected_retired, export_formula=None):
    """Rebuild each singleton’s source labels and join exact finder members to stock PCs."""
    pcs = array("I")
    pcs.frombytes(trace.read_bytes())
    if sys.byteorder != "little":
        pcs.byteswap()
    require(pcs.itemsize == 4 and len(pcs) + 1 == expected_retired, "Incomplete stock retirement trace")
    counts = Counter(pcs)
    starts = {pcs[0], pcs[-1] + 4}
    starts.update(b for a, b in zip(pcs, pcs[1:]) if a + 4 != b)
    found = finder.extractCandidates(finder.readProgram(elf, prefix + "objdump"), counts, starts, maxSize=5)
    files = [str(p) for p in assembly]
    scanned = {f: scan(f, str(work), prefix, flags) for f in files}
    def link_rewrite(mode):
        linked = work / (mode + ".elf")
        binary = linked.with_suffix(".bin")
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            ROOT / "hw/sw/startup.S", *(work / (p.stem + "." + mode + ".s") for p in assembly), "-lm", "-o", linked)
        run(prefix + "objcopy", "-O", "binary", linked, binary)
        return linked, binary.read_bytes()

    export_image = export_elf = None
    placement, inventory = [], []
    for rank, row in enumerate(found, 1):
        formula, size = row["formula"], row["size"]
        slots = [{"formula": formula, "slot": 0, "funct3": 0, "size": size}]
        sites, edits, _ = rewrite(files, {"slots": slots}, str(work), prefix, flags, scanned, retained_input_root=True)
        for f in files:
            write(f, str(work), edits)
        marked, marked_flat = link_rewrite("marked")
        require(marked_flat == image, "Labels changed the linked stock image")
        labels, _ = symbols(marked, prefix)
        occurrences = {tuple(int(pc, 16) for pc in site["pcs"]): site for site in row["occurrences"]}
        credited = []
        for site in sites:
            members = tuple(labels[k] for k in site["labels"])
            if site["status"] != "fused" or not counts[members[-1]]:
                continue
            require(members in occurrences and len(members) == size
                    and all(counts[pc] == occurrences[members]["blockRuns"] for pc in members),
                    f"Executed source placement differs from stock finder for {formula}")
            credited.append(dict(pcs=[hex(pc) for pc in members], runs=counts[members[-1]], function=site["function"]))
        saved = sum(s["runs"] for s in credited) * (size - 1)
        if formula == export_formula and saved > 0:
            export_elf, export_image = link_rewrite("fused")
            require(export_image != image, "Requested fusion left the software image unchanged")
        identity = ARCHIVE.candidate_id(program, formula)
        inventory.append(ARCHIVE.Candidate(program, formula, identity, rank, len(credited), saved, None, size))
        placement.append(dict(finder_rank=rank, formula=formula, candidate_id=identity, size=size,
                              finder_saved=row["saved"], placed_saved=saved, sites=credited,
                              estimated_cycles_saved=selection.estimated_cycles_saved(formula, size, saved)))
    require(export_formula is None or export_image is not None, "Requested singleton has no executed placement")
    return inventory, placement, export_image, export_elf


def discover(work, prefix, flags, assembly, elf, image, expected_retired, export_formula=None):
    inventory, placement, export_image, export_elf = find_placements(
        "crc32", work, prefix, flags, assembly, elf, image, work / "pc.u32", expected_retired, export_formula)
    old = {c.formula for c in ARCHIVE.public_inventory() if c.program == "crc32"}
    offset, training = selection.overhead_fold("crc32", old | {c.formula for c in inventory},
                                              ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv"),
                                              selection.isolated_training_labels())
    pool = selection.corrected(ARCHIVE.shortlist(inventory)["crc32"], selection.model_points(), offset)
    return {"maximum_formula_size": 5, "retained_input_root": True, "candidates": placement,
            "stock_flat_sha256": sha(image), "raw_pc_trace_sha256": sha((work / "pc.u32").read_bytes()),
            "calibration_offset_lut4": offset, "calibration_cores": [t["build"] for t in training],
            "prebuild_three_request_prefixes": {
                str(cap): {name: [{"candidate_id": c.identity, "formula": c.formula,
                                   "integrated_resource_prediction": c.integrated_prediction}
                                  for c in ARCHIVE.ranking(pool, name, cap)[:3]]
                           for name in ("frequency", "integrated_cycle")} for cap in ARCHIVE.CAPS}}, export_image, export_elf


def write_placement(path, ranking):
    keys = ("program", "formula", "rank", "size", "placeable_sites_executed", "placeable_saved",
            "retained_input_root", "stock_flat_sha256")
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for row in ranking["candidates"]:
            writer.writerow(dict(program="crc32", formula=row["formula"], rank=row["finder_rank"],
                                 size=row["size"], placeable_sites_executed=len(row["sites"]),
                                 placeable_saved=row["placed_saved"], retained_input_root=True,
                                 stock_flat_sha256=ranking["stock_flat_sha256"]))


def measure(work, prefix, embench, observer, spike, rank_output=None, firmware_output=None, placement_output=None,
            export_formula=None, candidate_output=None, firmware_elf_output=None, candidate_elf_output=None):
    archived = ROOT / "results/cpu-node-pace"
    stock = json.loads((archived / "retained-crc32.json").read_text())
    run_proof = json.loads((archived / "retained-crc32-execution.json").read_text())
    cc = prefix + "gcc"
    pinned = json.loads((ROOT / "results/pace-cycle-selection/native/environment.json").read_text())["tools"]
    require(sha(Path(cc).read_bytes()) == pinned["xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-gcc"]["sha256"],
            "Unexpected xPack compiler")
    require(sha(observer.read_bytes()) == stock["stock_observer_sha256"] and
            sha(spike.read_bytes()) == run_proof["spike_sha256"], "Unexpected stock observer or Spike")
    flags = [*FLAGS, "-I", embench / "support"]
    hooks = ROOT / "benchmarks/embench-hooks.c"
    main = embench / "support/main.c"
    support = embench / "support/beebsc.c"
    program = embench / "src/crc32/crc_32.c"
    # No edits to the two translation units. The compiler sees both function bodies together.
    joined = work / "joint.c"
    joined.write_text('#include "beebsc.c"\n#include "crc_32.c"\n')
    flags += ["-I", program.parent]
    rows = {}
    expected = reference_indices()
    for variant, sources in (("separate", [hooks, main, support, program]), ("joint", [hooks, main, joined])):
        assembly = []
        for src in sources:
            out = work / (src.stem + ".s")
            run(cc, *flags, "-S", src, "-o", out)
            assembly.append(out)
        images, elfs = {}, {}
        for target, startup in (("core", ROOT / "hw/sw/startup.S"), ("spike", ROOT / "src/spike-setup/startup.S")):
            elf = work / (variant + "-" + target + ".elf")
            binary = elf.with_suffix(".bin")
            run(cc, *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld", startup,
                *assembly, "-lm", "-o", elf)
            run(prefix + "objcopy", "-O", "binary", elf, binary)
            images[target], elfs[target] = binary, elf
        core = images["core"].read_bytes()
        sim = images["spike"].read_bytes()
        require(core[8:12] == bytes.fromhex("13000000") and sim[8:12] == bytes.fromhex("73905230")
                and core[:8] + core[12:] == sim[:8] + sim[12:], "Unexpected Spike-specific changes")
        labels, _ = symbols(elfs["core"], prefix)
        obs = json.loads(run(observer, images["core"],
                             *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                             "400000000", work / "pc.u32"))
        require(obs["error"] is None and obs["exit_word"] == 1, "Stock benchmark output failed")
        trace = work / "commits.log"
        run(spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", "--log=" + str(trace), elfs["spike"])
        with trace.open("rb") as log:
            checks = check_trace(log, labels["crc_32_tab"], expected)
        require(obs["instret"] == checks["spike_instret"], "Stock simulation and Spike retirement counts differ")
        rows[variant] = dict(flat_sha256=sha(core), spike_flat_sha256=sha(sim), table_base=hex(labels["crc_32_tab"]),
                             window_cycles=obs["window_cycles"], stock_exit_word=obs["exit_word"], **checks)
        if variant == "separate":
            require(sha(core) == stock["stock_image_sha256"] and checks["matches_reference_stream"]
                    and obs["window_cycles"] == stock["stock_cycles"] and obs["instret"] == stock["stock_instret"],
                    "Separate-translation-unit stock control differs from archive")
    same_work = rows["joint"]["matches_reference_stream"]
    if same_work:
        if rank_output or placement_output or export_formula:
            ranking, candidate_image, candidate_elf = discover(work, prefix, flags, assembly, elfs["core"], core, obs["instret"], export_formula)
            if candidate_output:
                candidate_output.write_bytes(candidate_image)
            if candidate_elf_output:
                shutil.copyfile(candidate_elf, candidate_elf_output)
            if rank_output:
                rank_output.write_text(json.dumps(ranking, indent=2) + "\n")
            if placement_output:
                write_placement(placement_output, ranking)
        if firmware_output:
            firmware_output.write_bytes(core)
        if firmware_elf_output:
            shutil.copyfile(elfs["core"], firmware_elf_output)
    else:
        require(not (rank_output or firmware_output or placement_output or candidate_output
                     or firmware_elf_output or candidate_elf_output), "Workload parity failed for requested firmware or ranking")
    return {"program": "crc32", "change": "Compile unchanged beebsc.c and crc_32.c in a single translation unit.",
            "flags": FLAGS, "configuration": "Stock PicoRV32 ENABLE_MUL=1 ENABLE_DIV=1 ENABLE_FAST_MUL=0, iterative shifts",
            "source_sha256": {f.name: sha(f.read_bytes()) for f in [hooks, main, support, program, joined]},
            "compiler_sha256": sha(Path(cc).read_bytes()), "observer_sha256": stock["stock_observer_sha256"],
            "spike_sha256": run_proof["spike_sha256"], "reference_table_reads": len(expected),
            "reference_indices_sha256": sha(expected), "measurements": rows,
            "same_stock_rtl_and_clock": True, "integrated_lut4_delta": 0,
            "software_speedup_if_equal_work": rows["separate"]["window_cycles"] / rows["joint"]["window_cycles"] if same_work else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    for name in ("embench", "observer", "spike"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--rank-output", type=Path, help="Re-run candidate discovery on the validated joint firmware")
    parser.add_argument("--placement-output", type=Path, help="Export the stock placement CSV for the selection CLI")
    parser.add_argument("--firmware-output", type=Path, help="Export the validated stock-CPU flat image")
    parser.add_argument("--candidate-formula", help="Optional eligible singleton to assemble for the optimized firmware")
    parser.add_argument("--candidate-output", type=Path, help="Export the singleton firmware with hardware startup")
    parser.add_argument("--firmware-elf-output", type=Path, help="Export the validated stock ELF with hardware startup")
    parser.add_argument("--candidate-elf-output", type=Path, help="Export the validated singleton ELF with hardware startup")
    args = parser.parse_args()
    if bool(args.candidate_formula) != bool(args.candidate_output or args.candidate_elf_output):
        parser.error("--candidate-formula requires --candidate-output or --candidate-elf-output and vice versa")
    with TemporaryDirectory(prefix="isaforge-crc32-software-") as scratch:
        print(json.dumps(measure(Path(scratch), args.prefix, args.embench.resolve(), args.observer.resolve(),
                                 args.spike.resolve(), args.rank_output, args.firmware_output, args.placement_output,
                                 args.candidate_formula, args.candidate_output,
                                 args.firmware_elf_output, args.candidate_elf_output),
                         indent=2))
