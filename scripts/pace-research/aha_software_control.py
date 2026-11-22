"""Measure the AHA-Mont64 zero-LUT control and verify binding after the rewrite."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
from struct import iter_unpack
import subprocess

from aha_bound_firmware import ADD, BASE, COMMIT, MASK, OR, PROGRAM, REG, SLOT0
from crc32_retained_placement import FLAGS, ROOT, require, run, symbols
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.rewrite import write
from hw.engine.route_gate import read_stock_baseline
from stock_double import digest, linked_layout, observe, replace_shifts, summarize


SHIFT = re.compile(r"(?m)^([ \t]*)slli[ \t]+(\w+),[ \t]*(\w+),[ \t]*1(?=[ \t]*(?:#|$))")
FORMULAS = {f: f.replace("slli(in1,1)", "add(in1,in1)") for f in (ADD, OR)}


def double_assembly(source):
    return SHIFT.sub(r"\1add\t\2,\3,\3", source)


def compare_logs(previous, optimized, patches, labels, verified):
    """Authenticate the previous Spike log and compare every ordered architectural effect."""
    hashes = [sha256(), sha256()]
    markers, positions, exits = [], [], []
    custom = Counter()
    applied = 0
    tohost = re.compile(rb"\bmem 0x%08x (0x[0-9a-f]+)\b" % labels["tohost"])
    with previous.open("rb") as before, optimized.open("rb") as after:
        for index, (a, b) in enumerate(zip_longest(before, after), 1):
            require(a is not None and b is not None, "Spike stream lengths differ")
            hashes[0].update(a)
            hashes[1].update(b)
            old = COMMIT.fullmatch(a)
            require(old is not None, f"Malformed reference commit {index}")
            priv, address, insn, effects = old.groups()
            pc, word = int(address, 16), int(insn, 16)
            if pc in patches:
                original, replacement = patches[pc]
                new = COMMIT.fullmatch(b)
                require(word == original and new is not None
                        and new.groups() == (priv, address, f"0x{replacement:08x}".encode(), effects),
                        f"Incorrect optimized commit {index}")
                applied += len(markers) == 1
            else:
                require(a == b, f"Unpatched commit {index} differs")
            if word & 0xfffff07f == 0xc0202073:
                writes = dict((int(reg), int(value, 16)) for reg, value in REG.findall(effects))
                markers.append(writes[(word >> 7) & 31])
                positions.append(index)
            if word & 0x7f == 0x0b:
                require(word & MASK == SLOT0, "Unexpected singleton encoding")
                custom[len(markers) == 1] += 1
            if word & 0x7f == 0x23 and (store := tohost.search(effects)):
                exits.append((index, int(store[1], 16)))
    require(hashes[0].hexdigest() == verified["log_sha256"]["singleton"], "Unauthenticated reference Spike log")
    require(markers == verified["roi_markers"] and markers[1] - markers[0] == positions[1] - positions[0]
            == verified["roi_instret"] and index == verified["logged_commits"], "ROI markers or retirement differ")
    require(len(exits) == 1 and exits[0][0] > positions[1] and exits[0][1] == 1, "Benchmark did not verify")
    require(custom[True] == sum(verified["roi_custom"].values()) and sum(custom.values())
            == verified["total_custom_results_checked"], "Singleton execution counts differ")
    return {"roi_instret": markers[1] - markers[0], "roi_markers": markers, "logged_commits": index,
            "verified_tohost": 1, "ordered_architectural_effects_equal": True,
            "roi_custom_executions": custom[True], "total_custom_executions": sum(custom.values()),
            "roi_replaced_shift_executions": applied, "optimized_log_sha256": hashes[1].hexdigest()}


def audit(args):
    from hw.engine.units import plan

    raw_dir, work, prefix = args.reference / "raw", args.work, str(args.cross / "riscv-none-elf-")
    require(len(os.sched_getaffinity(0)) == 1 and not any(work.iterdir()), "Pin to one CPU and use empty scratch")
    reference_bytes = (args.reference / "result.json").read_bytes()
    ref = json.loads(reference_bytes)
    for key, path in (("cc", Path(prefix + "gcc")), ("observer", args.observer), ("spike", args.spike)):
        require(digest(path.read_bytes()) == ref["tool_sha256"][key], f"Wrong {key}")
    flags = [*FLAGS, "-I", str(args.embench / "support")]
    files = []
    asm_hashes = {}
    for stem in ("embench-hooks", "main", "beebsc", "mont64"):
        original = (raw_dir / f"{stem}.s").read_bytes()
        optimized = double_assembly(original.decode()).encode()
        path = work / f"{stem}.s"
        path.write_bytes(optimized)
        files.append(str(path))
        asm_hashes[path.name] = {"original": digest(original), "optimized": digest(optimized)}

    startups = {}
    for variant, source in (("pico", "hw/sw/startup.S"), ("spike", "src/spike-setup/startup.S")):
        path = work / f"{variant}-startup.S"
        path.write_text(double_assembly((ROOT / source).read_text()))
        # Passing .S straight to the link embeds GCC's random temporary object
        # name in the ELF symbol table, even when the executable bytes match.
        obj = work / f"{variant}-startup.o"
        run(prefix + "gcc", *flags, "-c", path, "-o", obj)
        startups[variant] = obj

    def link(name, paths, variant):
        elf, flat = work / f"{name}.elf", work / f"{name}.bin"
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            startups[variant], *paths, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return elf, flat.read_bytes()

    stock_elf = raw_dir / "stock-pico.elf"
    stock_flat = (raw_dir / "stock-pico.bin").read_bytes()
    require(digest(stock_flat) == ref["stock_flat_sha256"], "Unauthenticated stock image")
    text, labels = linked_layout(stock_elf, prefix + "readelf")
    require(stock_elf.read_bytes()[text["elf_file_offset"]:][:text["size"]] == stock_flat[:text["size"]],
            "Stock executable section differs from its flat image")
    control_flat, patches = replace_shifts(stock_flat, BASE, text["size"])
    optimized_elf, rebuilt = link("control-relinked", files, "pico")
    require(rebuilt == control_flat and linked_layout(optimized_elf, prefix + "readelf") == (text, labels),
            "Optimized source differs from stock binary patch or changes layout")
    stock, stock_pcs = observe(args.observer, work, "stock", stock_flat, labels)
    control, control_pcs = observe(args.observer, work, "control", control_flat, labels)
    require(stock == ref["stock_cpu"] and digest(stock_pcs) == ref["stock_roi_pcs_sha256"],
            "Stock replay differs from the authenticated observer")
    software = summarize({"program": PROGRAM, "trace_window": {
        "instret_start": 0, "instret_stop": stock["instret"], "trace_instructions": len(stock_pcs) // 4,
    }}, stock, stock_pcs, control, control_pcs, patches, {
        "reference_receipt_sha256": digest(reference_bytes), "stock_pico_flat_sha256": digest(stock_flat),
        "control_pico_flat_sha256": digest(control_flat), "observer_executable_sha256": ref["tool_sha256"]["observer"],
    })
    software["control_roi_pc_sha256"] = digest(control_pcs)

    manifest = plan([{"formula": ADD, "size": 3}], False)
    require(manifest["id"] == ref["firmware"]["singleton"]["physical_core"], "Wrong physical singleton")
    targets = [{"formula": f, "size": 3} for f in FORMULAS.values()]
    sites, edits, _ = rewrite_bound(files, manifest, targets, str(work), prefix, flags, yosys=args.yosys)
    for file in files:
        write(file, work, edits)
    marked_elf, marked_flat = link("control-marked", [work / f"{Path(f).stem}.marked.s" for f in files], "pico")
    require(marked_flat == control_flat, "Labeling optimized sites modified the firmware")
    marked = symbols(marked_elf, prefix)[0]
    counts = Counter(pc for pc, in iter_unpack("<I", control_pcs))
    actual = []
    for site in sites:
        if site["status"] != "fused":
            continue
        pcs = [marked[label] for label in site["labels"]]
        hits = counts[pcs[0]]
        require(all(counts[pc] == hits for pc in pcs), "Optimized site members have different counts")
        actual.append({"formula": site["formula"], "pcs": [hex(pc) for pc in pcs], "runs": hits,
                       "assembly": site["original"], "placed_line": site["placed_line"]})
    expected = [{**site, "formula": FORMULAS[site["formula"]],
                 "assembly": [double_assembly(op) for op in site["assembly"]]} for site in ref["sites"]]
    require(actual == expected, "Optimized formulas changed placed sites, assembly, or execution counts")
    members = {pc for site in actual for pc in site["pcs"]}
    inside = sum(site["roi_hits"] for site in patches if site["pc"] in members)
    outside = software["roi_shift_executions"] - inside
    require((software["roi_shift_executions"], inside, outside) == (649728, 379008, 270720),
            "Unexpected partition of optimized shifts")
    patched_images = {}
    for variant in ("pico", "spike"):
        previous_elf = raw_dir / f"singleton-{variant}.elf"
        previous_flat = (raw_dir / f"singleton-{variant}.bin").read_bytes()
        role = ref["firmware"]["singleton"]
        require(digest(previous_flat) == role["fpga_flat_sha256" if variant == "pico" else "spike_flat_sha256"],
                "Wrong previously bound image")
        previous_text, previous_labels = linked_layout(previous_elf, prefix + "readelf")
        elf, flat = link("optimized-" + variant, [work / f"{Path(f).stem}.fused.s" for f in files], variant)
        patched, remaining = replace_shifts(previous_flat, BASE, previous_text["size"])
        require(flat == patched and linked_layout(elf, prefix + "readelf") == (previous_text, previous_labels),
                "Optimized binding differs from patching the previously bound firmware")
        patched_images[variant] = {"elf_sha256": digest(elf.read_bytes()), "flat_sha256": digest(flat)}
    log = work / "optimized-singleton.log"
    subprocess.run([args.spike, "--isa=rv32im_zicntr", "-m16", "--extlib=" + str(args.extension),
                    "--extension=aha_single", "--log-commits", "--log=" + str(log), elf], check=True, timeout=120)
    executed = {int(s["pc"], 16): (int(s["stock_word"], 16), int(s["control_word"], 16)) for s in remaining}
    functional = compare_logs(raw_dir / "singleton.log", log, executed, previous_labels, ref["functional"])
    require(functional["roi_replaced_shift_executions"] == outside, "Functional shifted executions differ")
    baseline = read_stock_baseline(ROOT / "hw/results/baseline.csv", PROGRAM)
    single = ref["firmware"]["singleton"]["historical"]
    cost_difference = software["stock_cycles_per_shift"] - software["stock_cycles_per_doubled_add"]
    combined_cycles = ref["projected_singleton_cycles"] - outside * cost_difference
    frequency_ratio = min(1, single["median_mhz"] / float(baseline["fmax_mhz"]))
    return {"program": PROGRAM, "software_control": software, "source_assembly_sha256": asm_hashes,
            "physical_core": manifest["id"], "matched_sites": actual, "firmware": patched_images,
            "inside_bound_sites_roi_shifts": inside, "outside_bound_sites_roi_shifts": outside,
            "functional": functional, "hardware_builds": 0, "integrated_combined_cycles_measured": None,
            "projection": {"combined_cycles": combined_cycles,
                           "cycle_savings_from_disjoint_software_rewrites": outside * cost_difference,
                           "stock_median_mhz": float(baseline["fmax_mhz"]), "singleton_median_mhz": single["median_mhz"],
                           "integrated_lut_delta_from_archived_singleton": single["integrated_delta"],
                           "clock_adjusted_speedup_vs_original_stock": stock["window_cycles"] / combined_cycles * frequency_ratio,
                           "clock_adjusted_speedup_vs_optimized_stock": control["window_cycles"] / combined_cycles * frequency_ratio}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("reference", "work", "cross", "embench", "spike", "extension", "observer", "yosys"):
        parser.add_argument("--" + key, type=lambda path: Path(path).resolve(), required=True)
    print(json.dumps(audit(parser.parse_args()), indent=2, allow_nan=False))
