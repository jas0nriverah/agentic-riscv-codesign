"""Measure the generic ADDI fold for PicoJPEG on one unchanged stock simulator."""

import argparse
from array import array
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from isaforge.software_dominance import disjoint_addi_folds, find_addi_folds

from hw.engine import finder as engine_finder
from hw.engine.asmscan import functionOf, scan
from hw.engine.placeability import symbols

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "results/cpu-node-pace/software/protocol.json"
ARCHIVE = ROOT / "results/selection-iterations/workloads/picojpeg-stock-and-sites.json"
FLAGS = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17", "-DCPU_MHZ=1", "-DWARMUP_HEAT=1"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*command):
    return subprocess.check_output(command, cwd=ROOT, text=True, timeout=180)


def write_assembly(source, target, labels=None, folds=()):
    labels = labels or {}
    deleted = {line for fold in folds for line in fold.members}
    replacements = {fold.placed_line: f"\t{fold.assembly}\n" for fold in folds}
    data = []
    for number, line in enumerate(source.read_text().splitlines(keepends=True), 1):
        data.extend(f"{name}:\n" for name in labels.get(number, ()))
        if number in deleted:
            if number in replacements:
                data.append(replacements[number])
        else:
            data.append(line)
    target.write_text("".join(data))


def read_stock_blocks(elf, pcs, objdump):
    code = engine_finder.finder.readProgram(elf, objdump)
    sequence = array("I")
    sequence.frombytes(pcs.read_bytes())
    require(sys.byteorder == "little" and sequence.itemsize == 4, "Expected little-endian uint32 PCs")
    runs = Counter(sequence)
    require(set(runs) <= code.keys(), "Trace PC missing in stock ELF")
    starts = {current for previous, current in zip(sequence, sequence[1:]) if current != previous + 4}
    starts.update((sequence[0], sequence[-1] + 4))
    blocks = {pc: block for block in engine_finder.finder.findBlocks(code, starts) for pc in block}
    return code, blocks, runs


def matched_stock_site(fold, pcs, code, blocks, runs):
    first, root = pcs
    if not runs[root]:
        return False
    block = blocks[root]
    if first not in block or runs[first] != runs[root]:
        return False
    finder = engine_finder.finder
    members = {block.index(first), block.index(root)}
    sources = finder.findSources(block, code)
    last_writes = finder.findLastWrites(block, code)
    return (finder.followsRules(members, block, code, sources, last_writes)
            and finder.describe(members, block, code, sources) == fold.formula)


def measure(args):
    archive = json.loads(ARCHIVE.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    cpu = protocol["native_execution"]["cpu"]
    require(os.sched_getaffinity(0) == {cpu}, f"Run this comparison pinned to CPU {cpu}")
    prefix = str(args.cross_bin / "riscv-none-elf-")
    for key in ("GCC_ROOT", "COMPILER_PATH", "GCC_EXEC_PREFIX", "LIBRARY_PATH", "CPATH"):
        os.environ.pop(key, None)
    os.environ["PATH"] = f"{args.cross_bin}:{os.environ['PATH']}"
    flags = [*FLAGS, "-I", str(args.embench / "support")]
    support = [ROOT / "benchmarks/embench-hooks.c", args.embench / "support/main.c",
               args.embench / "support/beebsc.c"]
    sources = [args.embench / f"src/picojpeg/{name}.c" for name in ("libpicojpeg", "picojpeg_test")]
    source_hashes = {}
    for name, expected in archive["sources"].items():
        prefix_path = "benchmarks/embench/"
        path = args.embench / name.removeprefix(prefix_path) if name.startswith(prefix_path) else ROOT / name
        source_hashes[name] = digest(path)
        require(source_hashes[name] == expected, f"Source pin differs for {name}")
    trace_hash = digest(args.pcs)
    require(trace_hash == archive["stock_observer"]["roi_pcs_sha256"], "Wrong stock trace")
    require(digest(args.stock_bin) == archive["stock_image_sha256"], "Wrong stock binary")
    supplied_bin = args.work / "stock-from-elf.bin"
    run(prefix + "objcopy", "-O", "binary", args.stock_elf, supplied_bin)
    require(supplied_bin.read_bytes() == args.stock_bin.read_bytes(), "Stock ELF does not match stock binary")

    def link(paths, name):
        elf = args.work / f"{name}.elf"
        binary = args.work / f"{name}.bin"
        run(prefix + "gcc", *flags, "-nostartfiles", "-T",
            ROOT / "src/spike-setup/memory-layout.ld", ROOT / "hw/sw/startup.S",
            *support, *paths, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, binary)
        return elf, binary

    assembly = []
    marked = []
    candidates = {}
    functions = {}
    for index, source in enumerate(sources):
        path = args.work / f"{source.stem}.s"
        marked_path = args.work / f"{source.stem}.marked.s"
        run(prefix + "gcc", *flags, "-S", source, "-o", path)
        lines = scan(str(path), str(args.work), prefix, flags)
        candidates[path] = find_addi_folds(lines)
        functions[path] = functionOf(lines)
        labels = {}
        labels_by_line = {}
        for fold in candidates[path]:
            for line in fold.members:
                if line not in labels:
                    labels[line] = f"addi_fold_{index}_{line}"
                labels_by_line[line] = [labels[line]]
        write_assembly(path, marked_path, labels=labels_by_line)
        assembly.append((path, labels))
        marked.append(marked_path)
    _, roundtrip = link([path for path, _ in assembly], "roundtrip")
    marked_elf, marked_bin = link(marked, "marked")
    stock_bytes = args.stock_bin.read_bytes()
    require(roundtrip.read_bytes() == marked_bin.read_bytes() == stock_bytes,
            "C, assembly, and marked binary bytes differ")
    addresses, _ = symbols(str(marked_elf), prefix)
    code, blocks, runs = read_stock_blocks(args.stock_elf, args.pcs, prefix + "objdump")
    require(sum(runs.values()) == archive["stock"]["instret"] - 1, "Wrong PC count")
    all_patches = []
    edited = []
    static_count = traced_count = 0
    for path, labels in assembly:
        member_pcs = {fold: tuple(addresses[labels[line]] for line in fold.members)
                      for fold in candidates[path]}
        traced = [fold for fold, pcs in member_pcs.items() if matched_stock_site(fold, pcs, code, blocks, runs)]
        chosen = disjoint_addi_folds(traced)
        static_count += len(candidates[path])
        traced_count += len(traced)
        for fold in chosen:
            pcs = member_pcs[fold]
            all_patches.append({
                "file": path.name, "function": functions[path][fold.members[-1]],
                "formula": fold.formula, "pcs": [hex(pc) for pc in pcs],
                "placed_at": "root" if fold.placed_line == fold.members[-1] else "first member",
                "assembly": fold.assembly, "runs": runs[pcs[-1]],
            })
        edit = args.work / f"{path.stem}.edited.s"
        write_assembly(path, edit, folds=chosen)
        edited.append(edit)
    known = protocol["known_site_before_execution"]
    require(any(row["function"] == known["function"] and row["formula"] == "addi(addi(in0,8),-1)"
                and row["runs"] == known["stock_window_executions"] for row in all_patches),
            "Known PicoJPEG site was not selected")
    edited_elf, edited_bin = link(edited, "edited")

    def simulate(elf, binary):
        names, _ = symbols(str(elf), prefix)
        return json.loads(run(args.simulator, binary, *(hex(names[name])
                              for name in ("tohost", "instret_start", "instret_stop")), "400000000"))

    original = simulate(args.stock_elf, args.stock_bin)
    require(original == archive["stock"], "Stock counters or verifier differ from the archived control")
    modified = simulate(edited_elf, edited_bin)
    require(modified["error"] is None and modified["exit_word"] == 1, "Edited verifier failed")
    instret_saved = original["instret"] - modified["instret"]
    require(instret_saved == sum(row["runs"] for row in all_patches),
            "Edited retired count differs from the all-sites stock projection")
    cycles_saved = original["window_cycles"] - modified["window_cycles"]
    return {
        "protocol_sha256": digest(PROTOCOL), "source_sha256": source_hashes,
        "stock_simulator_sha256": digest(args.simulator), "stock_pc_trace_sha256": trace_hash,
        "stock_binary_sha256": digest(args.stock_bin), "edited_binary_sha256": digest(edited_bin),
        "roundtrip_and_marked_match_stock": True, "stock": original, "software_only": modified,
        "local_candidates": static_count, "trace_corroborated_candidates": traced_count,
        "edits": all_patches, "instret_saved": instret_saved, "cycles_saved": cycles_saved,
        "cycle_speedup": original["window_cycles"] / modified["window_cycles"],
        "retain": cycles_saved > 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("cross-bin", "embench", "simulator", "stock-elf", "stock-bin", "pcs", "work"):
        parser.add_argument("--" + option, required=True, type=lambda path: Path(path).resolve())
    args = parser.parse_args()
    args.work.mkdir()
    print(json.dumps(measure(args), indent=2))


if __name__ == "__main__":
    main()
