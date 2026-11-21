"""Find full SHA-256 sigma expressions in a stock ELF and audit rewrite placement."""

import argparse
from array import array
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "hw/engine"), str(ROOT / "src")]
import candidates as finder
from asmscan import scan
from hw.engine.cycle_cost import cycles_per_fusion
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula
from placeability import symbols
from rewrite import rewrite, write
from units import MAX_UNITS

SIGNATURES = {
    ((2, 13, 22), ()): "S0",
    ((6, 11, 25), ()): "S1",
    ((7, 18), (3,)): "s0",
    ((17, 19), (10,)): "s1",
}
FLAGS = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17",
         "-DCPU_MHZ=1", "-DWARMUP_HEAT=1"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def terms(index, block, code, sources, depth=0):
    """Return (kind, right shift, reaching input definition) for each term."""
    if index is None:
        return []
    instruction = code[block[index]]
    reads = sources[index]
    op = instruction["op"]
    if op == "xor" and depth < 2 and len(reads) == 2:
        left, right = [terms(writer, block, code, sources, depth + 1)
                       for _, writer in reads]
        if left and right:
            return left + right
    if op in {"add", "or", "xor"} and len(reads) == 2:
        writers = [writer for _, writer in reads if writer is not None]
        if len(writers) == 2:
            left, right = sorted(writers, key=lambda member: code[block[member]]["op"])
            lo, hi = code[block[left]], code[block[right]]
            if (lo["op"], hi["op"]) == ("slli", "srli") and lo["imm"] + hi["imm"] == 32:
                if sources[left] == sources[right] and len(sources[left]) == 1:
                    return [("rotate", hi["imm"], sources[left][0])]
    if op == "srli" and len(reads) == 1:
        return [("shift", instruction["imm"], reads[0])]
    return []


def slice_members(root, source, sources):
    members = set()
    pending = [root]
    while pending:
        member = pending.pop()
        if member in members:
            continue
        members.add(member)
        pending.extend(writer for reg, writer in sources[member] if (reg, writer) != source)
    return members


def discover(code, runs, starts):
    families = defaultdict(list)
    for block in finder.findBlocks(code, starts):
        if not runs[block[0]]:
            continue
        if any(runs[pc] != runs[block[0]] for pc in block):
            raise ValueError(f"Mixed execution counts near {block[0]:#x}")
        sources = finder.findSources(block, code)
        last_writes = finder.findLastWrites(block, code)
        for root, pc in enumerate(block):
            if code[pc]["op"] != "xor":
                continue
            operands = terms(root, block, code, sources)
            inputs = {source for _, _, source in operands}
            if len(operands) != 3 or len(inputs) != 1:
                continue
            signature = tuple(tuple(sorted(amount for kind, amount, _ in operands if kind == name))
                              for name in ("rotate", "shift"))
            if signature not in SIGNATURES:
                continue
            name = SIGNATURES[signature]
            members = slice_members(root, inputs.pop(), sources)
            families[name].append({
                "root": f"{pc:#x}", "pcs": [f"{block[i]:#x}" for i in sorted(members)],
                "runs": runs[pc], "size": len(members),
                "formula": finder.describe(members, block, code, sources),
                "finder_legal": finder.followsRules(members, block, code, sources, last_writes),
            })
    if set(families) != set(SIGNATURES.values()):
        raise ValueError(f"Missing full sigma expressions: {sorted(families)}")
    return families


def verify_formulas(families):
    mask = (1 << 32) - 1
    rng = Random(20261120)
    inputs = [0, mask, 0xAAAAAAAA, 0x55555555]
    inputs.extend(1 << bit for bit in range(32))
    inputs.extend(rng.getrandbits(32) for _ in range(1024))
    for (rotations, shifts), name in SIGNATURES.items():
        formula = parse_formula(families[name][0]["formula"])
        for value in inputs:
            expected = 0
            for amount in rotations:
                expected ^= ((value >> amount) | (value << (32 - amount))) & mask
            for amount in shifts:
                expected ^= value >> amount
            if evaluate_formula(formula, value, 0) != expected:
                raise ValueError(f"{name} differs from the rotate/XOR reference at {value:#x}")
    return {"values_per_family": len(inputs), "random_seed": 20261120,
            "includes_all_32_basis_vectors": True, "passed": True}


def rewrite_and_link(names, families, opts, runs, stock, files, scanned, flags, work):
    plans = []
    for name in names:
        variants = {(site["formula"], site["size"]) for site in families[name]}
        if len(variants) != 1:
            raise ValueError(f"{name} has {len(variants)} formula/size variants")
        formula, size = variants.pop()
        slot = len(plans)
        plans.append({"slot": slot, "funct3": slot, "formula": formula, "size": size})
    sites, edits, _ = rewrite(files, {"slots": plans}, str(work), opts.prefix, flags, scanned)
    for path in files:
        write(path, str(work), edits)
    marked = work / "marked.elf"
    marked_bin = work / "marked.bin"
    subprocess.run(
        [opts.prefix + "gcc", *flags, "-nostartfiles", "-T",
         str(ROOT / "src/spike-setup/memory-layout.ld"), str(ROOT / "hw/sw/startup.S"),
         *(str(work / f"{Path(path).stem}.marked.s") for path in files),
         "-lm", "-o", marked], check=True, capture_output=True,
    )
    subprocess.run([opts.prefix + "objcopy", "-O", "binary", marked, marked_bin], check=True)
    if marked_bin.read_bytes() != stock:
        raise ValueError("Adding placement labels changed the stock binary")
    labels, _ = symbols(marked, opts.prefix)
    per_family = {}
    claimed_pcs = set()
    for plan, name in zip(plans, names):
        candidates = {tuple(site["pcs"]): site for site in families[name]}
        matched = set()
        fused_sites = executions = 0
        skipped = []
        placed = []
        placement_positions = Counter()
        for site in sites:
            if site["slot"] != plan["slot"]:
                continue
            pcs = tuple(f"{labels[label]:#x}" for label in site["labels"])
            root = labels[site["labels"][site["lines"].index(site["root_line"])]]
            frequency = runs[root]
            if not frequency:
                continue
            if pcs not in candidates or candidates[pcs]["runs"] != frequency:
                raise ValueError(f"Dependency slice differs from the rewriter at {root:#x}")
            matched.add(pcs)
            if site["status"] == "fused":
                if not candidates[pcs]["finder_legal"] or not claimed_pcs.isdisjoint(pcs):
                    raise ValueError(f"Illegal or overlapping fused site at {root:#x}")
                claimed_pcs.update(pcs)
                fused_sites += 1
                executions += frequency
                placement_positions[site["placed_at"]] += 1
                placed.append({"pcs": list(pcs), "runs": frequency})
            else:
                skipped.append({"root": f"{root:#x}", "runs": frequency, "reasons": site["reasons"]})
        if set(candidates) != matched:
            raise ValueError(f"{name} did not match every discovered site")
        cycles = cycles_per_fusion(plan["formula"], plan["size"])
        per_family[name] = {
            "placed_sites": fused_sites, "placed_executions": executions,
            "placement_positions": dict(placement_positions),
            "predicted_instret_saved": (plan["size"] - 1) * executions,
            "modeled_cycles_per_execution": cycles,
            "modeled_cycles_saved": cycles * executions,
            "skipped": skipped,
            **({"placed_pc_sets": sorted(placed, key=lambda site: tuple(int(pc, 16) for pc in site["pcs"]))}
               if len(names) == 1 else {}),
        }
    return {
        "priority": names, "supported_slot_count": len(names) <= MAX_UNITS,
        "marked_binary_matches_stock": True, "families": per_family,
        "predicted_instret_saved": sum(row["predicted_instret_saved"] for row in per_family.values()),
        "modeled_cycles_saved": sum(row["modeled_cycles_saved"] for row in per_family.values()),
    }


def stock_trace(opts, stock_bin, work):
    pcs_path = opts.pcs
    observation = None
    if opts.observer:
        pcs_path = work / "pcs.u32"
        labels, _ = symbols(opts.stock_elf, opts.prefix)
        args = [str(stock_bin), *(hex(labels[n]) for n in ("tohost", "instret_start", "instret_stop")),
                "400000000", str(pcs_path)]
        observation = json.loads(subprocess.check_output([str(opts.observer), *args], timeout=90))
        if observation["error"] is not None or observation["exit_word"] != 1:
            raise ValueError(f"Stock execution failed: {observation}")
    pcs = array("I")
    pcs.frombytes(pcs_path.read_bytes())
    if not pcs or sys.byteorder != "little" or pcs.itemsize != 4:
        raise ValueError("Expected a nonempty little-endian uint32 PC stream")
    if observation and len(pcs) != observation["instret"] - 1:
        raise ValueError("Stock observation and PC trace length differ")
    return pcs, digest(pcs_path), observation


def archived_finder_records():
    archive = ROOT / "hw/engine/results/placeability.csv"
    with archive.open(newline="") as rows:
        return {row["formula"]: tuple(int(row[key]) for key in ("size", "finder_sites", "finder_saved"))
                for row in csv.DictReader(rows) if row["program"] == "nettle-sha256"}


def archived_reference():
    archive = ROOT / "hw/engine/results/sweep-top10-placeable.csv"
    with archive.open(newline="") as rows:
        measured = next(row for row in csv.DictReader(rows)
                        if row["program"] == "nettle-sha256" and row["rank"] == "1")
    baseline = ROOT / "hw/results/baseline.csv"
    with baseline.open(newline="") as rows:
        stock = next(row for row in csv.DictReader(rows) if row["benchmark"] == "nettle-sha256")
    return {
        "stock_instret": int(stock["instret"]), "stock_cycles": int(stock["cycles"]),
        "fragment_formula": measured["formula"], "fragment_executions": int(measured["runs"]),
        "fragment_measured_instret_saved": int(measured["instret_delta"]),
        "fragment_measured_cycles_saved": int(measured["cycle_delta"]),
        "fragment_modeled_cycles_per_execution": cycles_per_fusion(measured["formula"], int(measured["size"])),
        "fragment_measured_lut4_delta": int(measured["lut_delta"]),
        "fragment_measured_speedup": float(measured["speedup"]),
    }


def audit(opts, work):
    stock_bin = work / "stock.bin"
    subprocess.run([opts.prefix + "objcopy", "-O", "binary", opts.stock_elf, stock_bin], check=True)
    pcs, trace_hash, observation = stock_trace(opts, stock_bin, work)
    runs = Counter(pcs)
    starts = {current for previous, current in zip(pcs, pcs[1:]) if current != previous + 4}
    starts.update((pcs[0], pcs[-1] + 4))
    code = finder.readProgram(opts.stock_elf, opts.prefix + "objdump")
    families = discover(code, runs, starts)
    formula_check = verify_formulas(families)
    baseline = finder.extractCandidates(code, runs, starts, maxSize=5)
    finder_records = {row["formula"]: (row["size"], row["places"], row["saved"])
                      for row in baseline}
    flags = [*FLAGS, "-I", str(opts.embench / "support")]
    sources = [ROOT / "benchmarks/embench-hooks.c", opts.embench / "support/main.c",
               opts.embench / "support/beebsc.c", opts.embench / "src/nettle-sha256/nettle-sha256.c"]
    files = []
    for source in sources:
        path = work / f"{source.stem}.s"
        subprocess.run([opts.prefix + "gcc", *flags, "-S", source, "-o", path], check=True)
        files.append(str(path))
    scanned = {path: scan(path, str(work), opts.prefix, flags) for path in files}
    stock = stock_bin.read_bytes()
    order = ["S1", "S0", "s1", "s0"]
    groups = [[name] for name in order] + [order[:MAX_UNITS]]
    placements = [rewrite_and_link(group, families, opts, runs, stock, files, scanned, flags, work)
                  for group in groups]
    reference = archived_reference()
    return {
        "schema": "isaforge-nettle-sha256-sigma-discovery-v1",
        "compiler": subprocess.check_output([opts.prefix + "gcc", "--version"], text=True).splitlines()[0],
        "compiler_flags": FLAGS,
        "source_sha256": {source.name: digest(source) for source in sources},
        "stock_binary_sha256": digest(stock_bin), "stock_pc_trace_sha256": trace_hash,
        "stock_observer_sha256": digest(opts.observer) if opts.observer else None,
        "stock_observation": observation, "roi_pcs": len(pcs), "distinct_roi_pcs": len(runs),
        "observed_pc_count_matches_archive": len(pcs) == reference["stock_instret"] - 1,
        "observed_stock_cycles_and_instret_match_archive": (
            observation["window_cycles"] == reference["stock_cycles"]
            and observation["instret"] == reference["stock_instret"] if observation else None),
        "default_finder_max_size": 5, "default_finder_formulas": len(baseline),
        "default_finder_archive_records_match": finder_records == archived_finder_records(),
        "default_finder_largest_candidate": max(row["size"] for row in baseline),
        "default_finder_best_overlap_safe_instret_saved": max(row["overlapSafeSaved"] for row in baseline),
        "max_hardware_slots": MAX_UNITS,
        "families": {name: {
            "formula": sites[0]["formula"], "size": sites[0]["size"], "sites": len(sites),
            "executions": sum(site["runs"] for site in sites),
            "finder_legal_sites": sum(site["finder_legal"] for site in sites),
            "example": sites[0],
        } for name, sites in families.items()},
        "rewrite_experiments": placements, "archived_reference": reference,
        "formula_reference_check": formula_check,
        "cycle_model": "Stock opcode latency estimates minus five cycles per custom instruction",
        "new_modified_core_measurements": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock-elf", required=True, type=Path)
    parser.add_argument("--embench", required=True, type=Path)
    parser.add_argument("--prefix", required=True, help="Absolute cross-toolchain prefix")
    parser.add_argument("--out", required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--observer", type=Path, help="Existing stock-window PC observer executable")
    source.add_argument("--pcs", type=Path, help="Stock inter-marker PCs as little-endian uint32")
    opts = parser.parse_args()
    # The PACE host GCC module overrides relocated cross-GCC's program search.
    for key in ("GCC_ROOT", "COMPILER_PATH", "GCC_EXEC_PREFIX", "LIBRARY_PATH", "CPATH"):
        os.environ.pop(key, None)
    with TemporaryDirectory(prefix="isaforge-sha256-") as temp:
        data = audit(opts, Path(temp))
    opts.out.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
