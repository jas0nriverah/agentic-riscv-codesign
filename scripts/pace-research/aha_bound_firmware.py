"""Reconstruct and execute the AHA-Mont64 two-slot and single-slot firmware using Spike."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
from struct import iter_unpack, pack

from crc32_retained_placement import ARCHIVE, FLAGS, ROOT, require, run, symbols
from edn_narrow_execution import COMMIT, REG, file_digest
from hw.engine.asmscan import scan
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.rewrite import rewrite, write
from hw.engine.route_gate import feasible_score, read_stock_baseline

PROGRAM = "aha-mont64"
TOOLS = ROOT / "results/cpu-node-pace/setup/tools.json"
REFERENCE = ROOT / "results/cpu-node-pace/software/edn-stock-double.json"
ADD = "add(srli(in0,31),slli(in1,1))"
OR = "or(srli(in0,31),slli(in1,1))"
BASE = 0x80000000
SLOT0 = 0x0400000b
SLOT1 = SLOT0 | 0x1000
MASK = 0xfe00707f
ROLES = ("pair", "singleton")


def verify_assembly_tools(cross, yosys=None):
    pins = json.loads(TOOLS.read_bytes())["executables"]
    programs = [(cross / f"riscv-none-elf-{name}", f"riscv-none-elf-{name}")
                for name in ("gcc", "nm", "objdump", "objcopy")]
    if yosys is not None:
        programs.extend([(yosys, "yosys"), (yosys.parent.parent / "libexec/yosys", "oss-cad-suite/libexec/yosys")])
    for path, name in programs:
        pin = pins.get(name)
        if pin is None:
            pin, = [v for k, v in pins.items() if Path(k).name == name]
        require(file_digest(path) == pin["sha256"], f"Wrong pinned executable: {name}")


def verify_logs(pair_path, single_path, images, symbols, changed, expected):
    """Compare the whole traces. Check every custom result against its pre-write operands."""
    regs = [0] * 32
    markers, marker_indices, exits = [], [], []
    timed, lifetime = Counter(), Counter()
    effect_hash = sha256()
    hashes = [sha256(), sha256()]
    tohost = re.compile(rb"\bmem 0x%08x (0x[0-9a-f]+)\b" % symbols["tohost"])
    with pair_path.open("rb") as pair, single_path.open("rb") as single:
        for index, lines in enumerate(zip_longest(pair, single), 1):
            a, b = lines
            require(a is not None and b is not None, "Spike streams differ in length")
            for h, line in zip(hashes, lines):
                h.update(line)
            rec = COMMIT.fullmatch(a)
            require(rec is not None, f"Malformed pair commit {index}")
            priv, address, insn, effects = rec.groups()
            pc, word = int(address, 16), int(insn, 16)
            target = changed.get(pc)
            if target is not None:
                observed = COMMIT.fullmatch(b)
                require(observed is not None and observed.groups() == (priv, address, f"0x{target:08x}".encode(), effects),
                        f"Architectural effects differ at remapped commit {index}")
                require(word == target ^ 0x1000, "Unexpected original slot")
            else:
                require(a == b, f"Non-remapped commit {index} differs")
            effect_hash.update(priv + b" " + address + effects + b"\n")
            writes = {int(reg): int(val, 16) for reg, val in REG.findall(effects)}
            if (word & 0xfffff07f) == 0xc0202073:
                markers.append(writes[(word >> 7) & 31])
                marker_indices.append(index)
                require(len(markers) <= 2, "Unexpected extra ROI marker")
            if (word & 0x7f) == 0x0b:
                form = word & MASK
                require(form in (SLOT0, SLOT1) and (form == SLOT1) == (target is not None), "Undeclared custom encoding")
                pos = pc - BASE
                require(pos >= 0 and images["pair"][pos:pos + 4] == pack("<I", word)
                        and images["singleton"][pos:pos + 4] == pack("<I", target or word), "Custom word differs from firmware")
                lhs, rhs = regs[(word >> 15) & 31], regs[(word >> 20) & 31]
                value = ((lhs >> 31) | (rhs << 1)) & 0xffffffff
                rd = (word >> 7) & 31
                require(writes == ({rd: value} if rd else {}), f"Bad custom result at {pc:#x}")
                lifetime[form] += 1
                if len(markers) == 1:
                    timed[form] += 1
            if word & 0x7f == 0x23 and (store := tohost.search(effects)):
                exits.append((index, int(store[1], 16)))
            for rd, value in writes.items():
                if rd:
                    regs[rd] = value
    require(len(markers) == 2 and markers[1] - markers[0] == marker_indices[1] - marker_indices[0],
            "Retirement markers disagree with complete commit stream")
    require(len(exits) == 1 and exits[0][0] > marker_indices[1] and exits[0][1] == 1,
            "Missing verified benchmark exit")
    require(timed == expected, "Custom execution counts differ from measured source sites")
    return {"logged_commits": index, "roi_instret": markers[1] - markers[0], "roi_markers": markers,
            "verified_tohost": 1, "all_ordered_architectural_effects_equal": True,
            "effects_sha256": effect_hash.hexdigest(), "log_sha256": dict(zip(ROLES, (h.hexdigest() for h in hashes))),
            "roi_custom": {hex(k): n for k, n in sorted(timed.items())},
            "total_custom_results_checked": sum(lifetime.values())}


def audit(args):
    from hw.engine.units import plan

    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Pin to one CPU and use empty scratch")
    prefix, work = str(args.cross / "riscv-none-elf-"), args.work
    verify_assembly_tools(args.cross, args.yosys)
    stock = read_stock_baseline(ROOT / "hw/results/baseline.csv", PROGRAM)
    stock_provenance = json.loads(REFERENCE.read_bytes())["provenance"]
    require(file_digest(args.observer) == stock_provenance["observer_executable_sha256"], "Unmatched stock observer")
    spike_sha = json.loads((ROOT / "results/cpu-node-pace/stock-shifts/edn-source.json").read_bytes())["verification"]["stock_spike_sha256"]
    require(file_digest(args.spike) == spike_sha, "Unmatched Spike")
    files = []
    sources = [ROOT / "benchmarks/embench-hooks.c", *(args.embench / "support" / name for name in ("main.c", "beebsc.c")),
               args.embench / "src/aha-mont64/mont64.c"]
    flags = [*FLAGS, "-I", str(args.embench / "support")]
    for src in sources:
        asm = str(work / (src.stem + ".s"))
        run(prefix + "gcc", *flags, "-S", src, "-o", asm)
        files.append(asm)
    scanned = {f: scan(f, str(work), prefix, flags) for f in files}
    for variant, startup in (("pico", "hw/sw/startup.S"), ("spike", "src/spike-setup/startup.S")):
        run(prefix + "gcc", *flags, "-c", ROOT / startup, "-o", work / (variant + "-startup.o"))

    def link(files, role, variant):
        stem = work / (role + "-" + variant)
        elf, flat = stem.with_suffix(".elf"), stem.with_suffix(".bin")
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            work / (variant + "-startup.o"), *files, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return symbols(elf, prefix)[0], flat.read_bytes(), elf

    labels, stock_flat, _ = link(files, "stock", "pico")
    order = ("tohost", "instret_start", "instret_stop")
    pcs = work / "stock.pcs"
    raw = json.loads(run(args.observer, work / "stock-pico.bin", *(hex(labels[k]) for k in order), "100000000", pcs))
    require(raw["exit_word"] == 1 and raw["error"] is None and (raw["window_cycles"], raw["instret"])
            == (int(stock["cycles"]), int(stock["instret"])), "Integrated stock control did not match")
    counts = Counter(pc for (pc,) in iter_unpack("<I", pcs.read_bytes()))
    require(sum(counts.values()) == raw["instret"] - 1, "Incomplete stock ROI")
    targets = [{"formula": f, "size": 3} for f in (ADD, OR)]
    manifests = {"pair": plan(targets, False), "singleton": plan(targets[:1], False)}
    require([manifests[r]["id"] for r in ROLES] == ["bd4b30362fb1", "ec5462b8cfca"], "Unexpected hardware identities")
    expected = {}
    records, source_sites, results, images, names, elf_paths = {}, {}, {}, {}, {}, {}
    for role in ROLES:
        m = manifests[role]
        record = json.loads((ARCHIVE.RESULTS / "builds" / (m["id"] + ".json")).read_bytes())
        require(record["id"] == m["id"] and record["priority"] == m["priority"] and not record["problems"]
                and record["programs"][PROGRAM]["verified"] and record["programs"][PROGRAM]["stock_unchanged"],
                "Unverified archived hardware")
        records[role] = record
        if role == "pair":
            sites, edits, _ = rewrite(files, m, str(work), prefix, flags, scanned)
            for f in (ADD, OR):
                expected[SLOT0 if f == ADD else SLOT1] = sum(s["runs"] for s in record["programs"][PROGRAM]["sites"]
                                                            if s["status"] == "fused" and s["formula"] == f)
        else:
            sites, edits, _ = rewrite_bound(files, m, targets, str(work), prefix, flags, scanned, yosys=args.yosys)
        for f in files:
            write(f, str(work), edits)
        marked, marked_flat, _ = link([work / (Path(f).stem + ".marked.s") for f in files], role + "-marked", "pico")
        require(marked_flat == stock_flat, "Site labels changed the original binary")
        actual = []
        for s in sites:
            if s["status"] != "fused":
                continue
            members = [marked[label] for label in s["labels"]]
            runs = counts[members[0]]
            require(all(counts[pc] == runs for pc in members), "Inconsistent executed group")
            actual.append({"formula": s["formula"], "pcs": [hex(pc) for pc in members], "runs": runs,
                           "assembly": s["original"], "placed_line": s["placed_line"]})
        previous = [{"formula": s["formula"], "pcs": s["pcs"], "runs": s["runs"], "assembly": s["original"],
                     "placed_line": s["placed_line"]} for s in records["pair"]["programs"][PROGRAM]["sites"] if s["status"] == "fused"]
        require(actual == previous, "Site identities, source operations, or counts differ from measured two-slot placement")
        source_sites[role] = actual
        fused = [work / (Path(f).stem + ".fused.s") for f in files]
        names[role], images[role], elf_paths[role] = link(fused, role, "spike")
        _, fpga, _ = link(fused, role, "pico")
        require(images[role][8:12] == bytes.fromhex("73905230") and fpga[8:12] == bytes.fromhex("13000000")
                and images[role][:8] + images[role][12:] == fpga[:8] + fpga[12:], "Unmatched hardware firmware")
        results[role] = {"physical_core": m["id"], "spike_flat_sha256": ARCHIVE.digest(images[role]),
                         "spike_elf_sha256": file_digest(elf_paths[role]), "fpga_flat_sha256": ARCHIVE.digest(fpga)}
    require(len(images["pair"]) == len(images["singleton"])
            and all(names["pair"][k] == names["singleton"][k] for k in order), "Remap changed linked layout")
    changed = {}
    a, b = (images[k] for k in ROLES)
    for i in range(0, len(a), 4):
        x, y = int.from_bytes(a[i:i + 4], "little"), int.from_bytes(b[i:i + 4], "little")
        if x != y:
            require(x & MASK == SLOT1 and x ^ y == 0x1000, "Unexpected firmware difference")
            changed[BASE + i] = y
    require(len(changed) == sum(s["formula"] == OR for s in source_sites["pair"]), "Wrong static remap count")
    for role, ext in (("pair", "aha_pair"), ("singleton", "aha_single")):
        cmd = [args.spike, "--isa=rv32im_zicntr", "-m16", "--extlib=" + str(args.extension),
               "--extension=" + ext, "--log-commits", "--log=" + str(work / (role + ".log")), elf_paths[role]]
        subprocess.run(cmd, check=True, timeout=120)
    functional = verify_logs(work / "pair.log", work / "singleton.log", images, names["pair"], changed, expected)
    require(functional["roi_instret"] == records["pair"]["programs"][PROGRAM]["instret"],
            "Spike retirement differs from archived integrated run")
    for role, record in records.items():
        raw_clocks = record["fmax_mhz"]["per_seed"]
        require(set(raw_clocks) == set(map(str, range(1, 11))) and all(x > 0 for x in raw_clocks.values())
                and abs(median(raw_clocks.values()) - record["fmax_mhz"]["median"]) <= .011
                and record["period_rule"]["rule"] == "T_fused = max(T_base, T_fused_measured)"
                and record["luts"]["baseline"] == int(stock["luts"]), "Mismatched integrated area or routing")
        row, = [r for r in record["rows"] if r["benchmark"] == PROGRAM]
        entry = record["programs"][PROGRAM]
        require((entry["cycles"], entry["baseline_cycles"]) == (row["candidate_cycles"], int(stock["cycles"]))
                and not record["problems"], "Mismatched hardware baseline")
        results[role]["historical"] = {"integrated_delta": record["luts"]["delta"], "cycles": entry["cycles"],
                                       "median_mhz": record["fmax_mhz"]["median"], "timing_adjusted": row["speedup"]}
    ref = results["pair"]["historical"]
    single = results["singleton"]["historical"]
    require(feasible_score(records["singleton"], stock, PROGRAM, 100) == single["timing_adjusted"], "Singleton clock mismatch")
    estimate = sum(estimated_cycles_saved(f, 3, 2 * expected[encoding]) for f, encoding in ((ADD, SLOT0), (OR, SLOT1)))
    require(int(stock["cycles"]) - estimate == ref["cycles"], "Independent cycle forecast differs from measured pair")
    return {"program": PROGRAM, "configuration": ARCHIVE.CONFIG, "hardware_builds_this_comparison": 0,
            "eligibility": "Two real 32-bit operations proved equivalent on all operands and placed into one physical slot.",
            "firmware": results, "stock_cpu": raw, "stock_roi_pcs_sha256": file_digest(pcs),
            "stock_flat_sha256": ARCHIVE.digest(stock_flat), "sites": source_sites["pair"],
            "changed_slot_pcs": [hex(pc) for pc in changed], "functional": functional,
            "prebuild_cycle_saving_from_disjoint_sites": estimate, "projected_singleton_cycles": ref["cycles"],
            "projected_singleton_speedup": int(stock["cycles"]) / ref["cycles"] * min(1, single["median_mhz"] / float(stock["fmax_mhz"])),
            "integrated_rebound_firmware_cycles": None,
            "source_sha256": {p.name: file_digest(p) for p in sources},
            "tool_sha256": {"spike": spike_sha, "observer": file_digest(args.observer), "cc": file_digest(Path(prefix + "gcc")),
                            "extension_source": file_digest(Path(__file__).with_name("aha_shift_spike.cc"))}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "cross", "embench", "spike", "extension", "observer", "yosys"):
        p.add_argument("--" + key, type=lambda value: Path(value).resolve(), required=True)
    print(json.dumps(audit(p.parse_args()), indent=2, allow_nan=False))
