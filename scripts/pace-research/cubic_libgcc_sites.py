"""Authenticate the hottest blocked Cubic object's sites against the matched stock trace.

This checks one known RV32 libgcc archive member. It reads with binutils and
does not reconstruct, rewrite, compile, link, or execute a program.
"""

import argparse
from array import array
import csv
from collections import Counter, defaultdict
from hashlib import sha256
import json
import lzma
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import candidates as finder
from hw.engine.asmscan import Line
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.rewrite import check, finderCounts, match
from hw.isaforge.features import parse_formula
from tracing import decode

CUBIC = ROOT / "results/cpu-node-pace/cubic"
FUNCTION = "__muldf3"
OBJECT = "muldf3.o"
FORMULA = "srli(slli(in0,16),16)"
ARCHIVED_BUILD = "97f20cdf7631"
ELIGIBLE_RELOCATIONS = {"R_RISCV_BRANCH", "R_RISCV_JAL", "R_RISCV_CALL_PLT", "R_RISCV_RELAX"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(payload):
    return sha256(payload).hexdigest()


def run(prefix, tool, *args):
    return subprocess.check_output([prefix + tool, *args], timeout=30)


def words(disassembly):
    return {int(address, 16): int(word, 16)
            for address, word in re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s",
                                           disassembly, flags=re.MULTILINE)}


def symbols(output):
    result = {}
    for row in output.splitlines():
        fields = row.split()
        if len(fields) == 8 and fields[0][:-1].isdigit() and fields[6] != "UND":
            result[fields[7]] = (int(fields[1], 16), int(fields[2]))
    return result


def exact_link_map(prefix, object_file, elf):
    relocations = defaultdict(dict)
    text = run(prefix, "objdump", "-r", "-j", ".text.__muldf3", object_file).decode()
    for address, kind, target in re.findall(r"^([0-9a-f]+)\s+(R_RISCV_\S+)\s+(\S+)", text, re.MULTILINE):
        require(kind in ELIGIBLE_RELOCATIONS, f"Unhandled member relocation {kind}")
        offset = int(address, 16)
        require(kind not in relocations[offset], f"Repeated relocation at {offset:#x}")
        relocations[offset][kind] = target
    local = symbols(run(prefix, "readelf", "-Ws", object_file).decode())
    linked = symbols(run(prefix, "readelf", "-Ws", elf).decode())
    start, old_size = local[FUNCTION]
    base, new_size = linked[FUNCTION]
    require(start == 0, "Expected the function at start of its object section")
    original = words(run(prefix, "objdump", "-d", "-j", ".text.__muldf3", object_file).decode())
    actual = words(run(prefix, "objdump", "-d", f"--start-address={base:#x}",
                       f"--stop-address={base + new_size:#x}", elf).decode())
    require(sorted(original) == list(range(0, old_size, 4)), "Incomplete original word coverage")
    require(sorted(actual) == list(range(base, base + new_size, 4)), "Incomplete linked word coverage")

    calls = sorted(offset for offset, relocs in relocations.items() if "R_RISCV_CALL_PLT" in relocs)
    removed = {offset + 4 for offset in calls}
    mapping = {offset: base + offset - 4 * sum(tail < offset for tail in removed)
               for offset in original if offset not in removed}
    require(set(mapping.values()) == set(actual) and set(relocations) <= mapping.keys(),
            "Relaxation mapping is not a bijection, or removed an independently relocated word")
    proven = Counter()
    for offset, pc in mapping.items():
        before, after = original[offset], actual[pc]
        relocs = relocations.get(offset, {})
        if not relocs:
            require(before == after and decode(before)[0] not in finder.JUMPS - {"jalr"},
                    f"Unrelocated opcode changed or needs a static target check at {pc:#x}")
            proven["unchanged_words"] += 1
            continue
        op, rd, _, _, immediate = decode(after)
        if offset in calls:
            require(set(relocs) == {"R_RISCV_CALL_PLT", "R_RISCV_RELAX"}
                    and relocs["R_RISCV_RELAX"] == "*ABS*"
                    and before == 0x00000097 and original[offset + 4] == 0x000080E7,
                    f"Unexpected call relaxation shape at {offset:#x}")
            require(op == "jal" and rd == 1 and pc + immediate == linked[relocs["R_RISCV_CALL_PLT"]][0],
                    f"Linked call target differs at {pc:#x}")
            proven["relaxed_calls"] += 1
            continue
        require(len(relocs) == 1 and decode(before)[:-1] == decode(after)[:-1],
                f"Control instruction changed at {pc:#x}")
        kind, target = next(iter(relocs.items()))
        require(kind in {"R_RISCV_BRANCH", "R_RISCV_JAL"} and
                pc + immediate == mapping[local[target][0]], f"Linked branch target differs at {pc:#x}")
        proven["matched_local_control_edges"] += 1
    return mapping, original, actual, proven


def timing_sensitivity(stock_cycles, candidate, object_runs):
    path = ROOT / f"hw/engine/results/builds/{ARCHIVED_BUILD}.json"
    receipt = json.loads(path.read_text())
    rows = ROOT / "hw/results/baseline.csv"
    with rows.open(newline="") as stream:
        baselines = {row["benchmark"]: row for row in csv.DictReader(stream)}
    edn = receipt["programs"]["edn"]
    require(receipt["id"] == ARCHIVED_BUILD and receipt["priority"] == [FORMULA]
            and not receipt["problems"] and edn["verified"] and edn["stock_unchanged"],
            "Archived singleton identity or verification changed")
    actual = receipt["fmax_mhz"]["median"]
    baseline = float(baselines["edn"]["fmax_mhz"])
    ratio = min(1, actual / baseline)
    scope = {}
    for name, retired in (("audited_object_only", object_runs),
                          ("optimistic_all_finder_sites", candidate["saved"])):
        saved = estimated_cycles_saved(FORMULA, candidate["size"], retired)
        ceiling = stock_cycles / (stock_cycles - saved)
        scope[name] = {
            "estimated_cycles_saved": saved, "stock_clock_speedup_ceiling": ceiling,
            "required_clock_ratio_to_beat_stock": 1 / ceiling,
            "speedup_if_archived_clock_ratio_transferred": ceiling * ratio,
        }
    return {
        "archived_singleton": ARCHIVED_BUILD, "archived_measured_program": "edn",
        "archived_candidate_mhz": actual, "archived_stock_mhz": baseline,
        "archived_lut4_delta": receipt["luts"]["delta"], "archived_clamped_clock_ratio": ratio,
        "local_stock_cycles": stock_cycles, "scenarios": scope,
        "scope": "Cross-environment clock sensitivity only; no local measurement or demonstrated library placement.",
    }


def audit(prefix, library, elf):
    trace_receipt = json.loads((CUBIC / "cubic-stock-and-sites.json").read_text())
    candidate = next(row for row in json.loads((CUBIC / "cubic-local-candidates.json").read_text())
                     if row["formula"] == FORMULA)
    trace = (CUBIC / trace_receipt["stock_observer"]["retained_trace_file"]).read_bytes()
    payload = lzma.decompress(trace)
    require(digest(payload) == trace_receipt["stock_observer"]["roi_pcs_sha256"],
            "Stock PC stream hash differs from qualification")
    path = array("I")
    path.frombytes(payload)
    require(path.itemsize == 4 and sys.byteorder == "little"
            and len(path) == trace_receipt["stock"]["instret"] - 1, "Stock PC stream count or format differs")
    runs = Counter(path)
    starts = {path[0], path[-1] + 4}
    starts.update(current for previous, current in zip(path, path[1:]) if current != previous + 4)

    with TemporaryDirectory(prefix="isaforge-cubic-object-") as work:
        work = Path(work)
        binary = work / "stock.bin"
        run(prefix, "objcopy", "-O", "binary", elf, binary)
        require(digest(binary.read_bytes()) == trace_receipt["stock_image_sha256"],
                "ELF is not the matching qualified stock executable")
        object_payload = run(prefix, "ar", "p", library, OBJECT)
        object_file = work / OBJECT
        object_file.write_bytes(object_payload)
        mapping, original, actual, proven = exact_link_map(prefix, object_file, elf)

    source_pc = {pc: offset for offset, pc in mapping.items()}
    program = finder.readProgram(elf, prefix + "objdump")
    by_start = {block[0]: block for block in finder.findBlocks(program, starts)}
    sites = []
    for site in candidate["occurrences"]:
        if site["symbols"] != [FUNCTION]:
            continue
        pcs = [int(pc, 16) for pc in site["pcs"]]
        block = by_start[int(site["blockStart"], 16)]
        members = {block.index(pc) for pc in pcs}
        offsets = [source_pc[pc] for pc in pcs]
        count = site["blockRuns"]
        require(all(runs[pc] == count and original[offset] == actual[pc]
                    for offset, pc in zip(offsets, pcs)), "Object or dynamic site differs")
        sources = finder.findSources(block, program)
        require(finder.describe(members, block, program, sources) == FORMULA
                and finder.followsRules(members, block, program, sources, finder.findLastWrites(block, program)),
                "Stock selector disagrees about the exact candidate")
        decoded = []
        for pc in block:
            line = Line(pc, "  instruction")
            line.words.append(actual[pc])
            decoded.append(line)
        found, inputs, reasons = match(parse_formula(FORMULA), decoded, max(members))
        require(found == members and not reasons, "Decoded linked block disagrees with the rewriter matcher")
        reasons = finderCounts(decoded, found, inputs, max(members))
        position, blocked = check(decoded, found, inputs, max(members))
        sites.append({"pcs": site["pcs"], "object_offsets": [hex(offset) for offset in offsets],
                      "stock_executions": count, "decoded_block_legal": not (reasons or blocked),
                      "decoded_placement_pc": hex(block[position]) if not (reasons or blocked) else None,
                      "instruction_words_hex": [f"{actual[pc]:08x}" for pc in pcs]})
    require(len({pc for site in sites for pc in site["pcs"]}) == 2 * len(sites),
            "Selected object memberships overlap")
    object_runs = sum(site["stock_executions"] for site in sites)
    return {
        "stock_binary_sha256": trace_receipt["stock_image_sha256"],
        "stock_pc_trace_sha256": digest(payload), "object_sha256": digest(object_payload),
        "object": f"libgcc.a:{OBJECT}", "function": FUNCTION, "formula": FORMULA,
        "object_text_bytes": 4 * len(original), "linked_text_bytes": 4 * len(actual),
        "object_to_stock_link_proof": proven, "whole_formula_stock_sites": candidate["places"],
        "whole_formula_stock_executions": candidate["runs"],
        "matching_object_sites": len(sites), "matching_object_stock_executions": object_runs,
        "legal_in_decoded_stock_blocks": sum(site["decoded_block_legal"] for site in sites),
        "timing_sensitivity": timing_sensitivity(trace_receipt["stock"]["window_cycles"], candidate, object_runs),
        "sites": sites, "compiler_invocations": 0, "linker_invocations": 0, "simulator_invocations": 0,
        "scope": "Exact stock site identity and local decoded legality. No library rewriting or placement build.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--libgcc", required=True, type=Path)
    parser.add_argument("--stock-elf", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.prefix, args.libgcc, args.stock_elf), indent=2))


if __name__ == "__main__":
    main()
