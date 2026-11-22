"""Verify AHA-Mont64 early input capture on the archived singleton's Spike model."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import iter_unpack
import subprocess

from aha_bound_firmware import ADD, BASE, COMMIT, MASK, PROGRAM, REG, SLOT0, file_digest, verify_assembly_tools
from aha_software_control import FORMULAS, double_assembly
from crc32_retained_placement import FLAGS, ROOT, require, run, symbols
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.rewrite import write
from stock_double import linked_layout

MEMORY = re.compile(rb"\bmem (0x[0-9a-f]+)(?: (0x[0-9a-f]+))?")


def trace(path, image, text_size, names, expected_by_pc=None):
    """Validate custom results, retirement and exit, and hash ordered surviving effects."""
    code = dict((BASE + i * 4, word) for i, (word,) in enumerate(iter_unpack("<I", image[:text_size])))
    registers = [0] * 32
    returns = {}
    counts = Counter()
    markers, positions, exits = [], [], []
    total_custom = 0
    raw, memory, control = sha256(), sha256(), sha256()
    events = Counter()
    marker_stores = {names["instret_start"]: 0, names["instret_stop"]: 1}
    previous_branch = None
    with path.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            raw.update(line)
            commit = COMMIT.fullmatch(line)
            require(commit is not None, f"Malformed commit {index}")
            priv, address, insn, effects = commit.groups()
            pc, word = int(address, 16), int(insn, 16)
            require(priv == b"3" and (pc < BASE or code.get(pc) == word), f"Wrong firmware commit {index}")
            opcode, rd = word & 0x7f, (word >> 7) & 31
            rs1, rs2 = (word >> 15) & 31, (word >> 20) & 31
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            if previous_branch is not None:
                branch_pc, branch_form = previous_branch
                control.update(f"{branch_form}:{int(pc != branch_pc + 4)}\n".encode())
                events["branches"] += 1
            previous_branch = (pc, word & 0x01fff07f) if opcode == 0x63 else None
            if word & 0xfffff07f == 0xc0202073:
                markers.append(writes[rd])
                positions.append(index)
            if opcode == 0x0b:
                value = ((registers[rs1] >> 31) | (registers[rs2] << 1)) & 0xffffffff
                require(word & MASK == SLOT0 and writes == ({rd: value} if rd else {}),
                        f"Invalid custom result at {pc:#x}")
                total_custom += 1
                if len(markers) == 1:
                    counts[pc] += 1
            if opcode in (0x67, 0x6f) and rd == 1:
                returns.setdefault(pc + 4, len(returns))
            for addr, value in MEMORY.findall(effects):
                target = int(addr, 16)
                data = int(value, 16) if value else writes.get(rd)
                if target == names["tohost"] and value:
                    exits.append((index, data))
                if target in marker_stores and opcode == 0x23 and data:
                    marker = marker_stores[target]
                    require(len(markers) == marker + 1 and data == markers[marker],
                            "Retirement marker store disagrees with its CSR read")
                    data = ("retirement_marker", marker)
                    events["retirement_marker_stores"] += 1
                if (rd == 1 and opcode == 0x03) or (rs2 == 1 and opcode == 0x23):
                    if data in returns:
                        data = ("return", returns[data])
                if names["tohost"] <= target < names["_end"]:
                    target = ("data", target - names["tohost"])
                memory.update(repr((opcode, word >> 12 & 7, target, data)).encode() + b"\n")
                events["memory_accesses"] += 1
            for reg, value in writes.items():
                if reg:
                    registers[reg] = value
    require(len(markers) == 2 and markers[1] - markers[0] == positions[1] - positions[0],
            "Inconsistent ROI retirement")
    require(events["retirement_marker_stores"] == 2, "Missing retirement marker stores")
    require(len(exits) == 1 and exits[0][0] > positions[1] and exits[0][1] == 1,
            "Benchmark did not verify")
    if expected_by_pc is not None:
        require(counts == expected_by_pc, "Dynamic custom sites differ from optimized stock trace")
    return {"log_sha256": raw.hexdigest(), "memory_sha256": memory.hexdigest(),
            "branch_sha256": control.hexdigest(), "compared_events": dict(events),
            "logged_commits": index, "roi_instret": markers[1] - markers[0], "roi_markers": markers,
            "verified_tohost": 1, "roi_custom_executions": sum(counts.values()),
            "total_custom_results_checked": total_custom}


def audit(args):
    from hw.engine.units import plan

    work = args.work
    require(len(os.sched_getaffinity(0)) == 1 and not any(work.iterdir()), "Pin to one CPU and use empty scratch")
    prefix = str(args.cross / "riscv-none-elf-")
    control_receipt = ROOT / "results/cpu-node-pace/semantic-reuse/aha-software.json"
    reference_receipt = ROOT / "results/cpu-node-pace/semantic-reuse/aha-firmware.json"
    control = json.loads(control_receipt.read_bytes())
    reference = json.loads(reference_receipt.read_bytes())
    verify_assembly_tools(args.cross, args.yosys)
    require(file_digest(args.spike) == reference["tool_sha256"]["spike"], "Wrong Spike executable")
    flags = [*FLAGS, "-I", str(args.embench / "support")]
    sources = []
    for name, hashes in control["source_assembly_sha256"].items():
        data = (args.control / name).read_bytes()
        original = (args.reference / name).read_bytes()
        require(sha256(data).hexdigest() == hashes["optimized"]
                and sha256(original).hexdigest() == hashes["original"]
                and data == double_assembly(original.decode()).encode(), f"Wrong source assembly {name}")
        source = work / name
        source.write_bytes(data)
        sources.append(str(source))
    starts = {}
    for variant, path in (("pico", "hw/sw/startup.S"), ("spike", "src/spike-setup/startup.S")):
        source = work / f"{variant}-startup.S"
        source.write_text(double_assembly((ROOT / path).read_text()))
        starts[variant] = source.with_suffix(".o")
        run(prefix + "gcc", *flags, "-c", source, "-o", starts[variant])

    def link(name, variant, suffix):
        elf = work / f"{name}.elf"
        flat = elf.with_suffix(".bin")
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            starts[variant], *(work / (Path(p).stem + suffix) for p in sources), "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return elf, flat.read_bytes()

    manifest = plan([{"formula": ADD, "size": 3}], False)
    require(manifest["id"] == control["physical_core"] == "ec5462b8cfca", "Wrong physical core")
    targets = [{"formula": f, "size": 3} for f in FORMULAS.values()]
    sites, edits, _ = rewrite_bound(sources, manifest, targets, str(work), prefix, flags, yosys=args.yosys,
                                     early_input_capture=True)
    accepted = [s for s in sites if s["status"] == "fused"]
    for source in sources:
        reference_labels = {site["placed_line"]: "early_" + site["id"] for site in edits.get(source, [])
                            if site["status"] == "fused"}
        write(source, work, edits)
        fused = work / (Path(source).stem + ".fused.s")
        custom = iter(reference_labels[number] for number in sorted(reference_labels))
        fused.write_text(re.sub(r"(?m)^[ \t]*\.insn r 0x0b, 0, 2,",
                                lambda m: next(custom) + ":\n" + m.group(), fused.read_text()))
        require(next(custom, None) is None, "Missing linked custom site label")

    marked, marked_image = link("stock-marked", "pico", ".marked.s")
    require(sha256(marked_image).hexdigest() == control["software_control"]["provenance"]["control_pico_flat_sha256"],
            "Marking sites changed optimized stock firmware")
    pcs = args.control / "control.pcs"
    require(file_digest(pcs) == control["software_control"]["control_roi_pc_sha256"], "Wrong stock ROI PC trace")
    stock_counts = Counter(pc for pc, in iter_unpack("<I", pcs.read_bytes()))
    marked_names = symbols(marked, prefix)[0]
    stock_sites = []
    for site in accepted:
        members = [marked_names[label] for label in site["labels"]]
        count = stock_counts[members[0]]
        require(all(stock_counts[pc] == count for pc in members), "Inconsistent member counts")
        stock_sites.append({"id": site["id"], "formula": site["formula"], "stock_pcs": [hex(pc) for pc in members],
                            "roi_hits": count, "assembly": site["original"], "placed_line": site["placed_line"]})
    member_pcs = [pc for site in stock_sites for pc in site["stock_pcs"]]
    require(len(set(member_pcs)) == len(member_pcs), "Overlapping accepted stock sites")
    previous_sites = {tuple(s["pcs"]): s for s in control["matched_sites"]}
    early_sites = {tuple(s["stock_pcs"]): s for s in stock_sites}
    require(previous_sites.keys() <= early_sites.keys(), "Early placement lost an existing site")
    for key, old in previous_sites.items():
        new = early_sites[key]
        require((old["formula"], old["assembly"], old["runs"]) == (new["formula"], new["assembly"], new["roi_hits"]),
                "An existing site changed its source identity or dynamic coverage")

    elf, image = link("early-spike", "spike", ".fused.s")
    pico, pico_image = link("early-pico", "pico", ".fused.s")
    require(image[8:12] == bytes.fromhex("73905230") and pico_image[8:12] == bytes.fromhex("13000000")
            and image[:8] + image[12:] == pico_image[:8] + pico_image[12:], "Unmatched Pico firmware")
    readelf = prefix + "readelf"
    early_text = linked_layout(elf, readelf)[0]
    early_names = symbols(elf, prefix)[0]
    custom_counts = Counter({early_names["early_" + s["id"]]: s["roi_hits"] for s in stock_sites if s["roi_hits"]})
    log = work / "early-spike.log"
    subprocess.run([args.spike, "--isa=rv32im_zicntr", "-m16", "--extlib=" + str(args.extension),
                    "--extension=aha_single", "--log-commits", "--log=" + str(log), elf], check=True, timeout=120)
    new = trace(log, image, early_text["size"], early_names, custom_counts)
    old_elf = args.control / "optimized-spike.elf"
    old_image = (args.control / "optimized-spike.bin").read_bytes()
    require(sha256(old_image).hexdigest() == control["firmware"]["spike"]["flat_sha256"], "Wrong old firmware")
    old = trace(args.control / "optimized-singleton.log", old_image, linked_layout(old_elf, readelf)[0]["size"],
                symbols(old_elf, prefix)[0])
    prior = control["functional"]
    require((old["log_sha256"], old["roi_instret"], old["roi_custom_executions"])
            == (prior["optimized_log_sha256"], prior["roi_instret"], prior["roi_custom_executions"]),
            "Previous optimized singleton result did not authenticate")
    for key in ("memory_sha256", "branch_sha256", "compared_events"):
        require(old[key] == new[key], f"Surviving architectural effects differ ({key}): {old[key]} != {new[key]}")
    added = [s for pcs, s in early_sites.items() if pcs not in previous_sites]
    gained = sum(s["roi_hits"] for s in added)
    delta = old["roi_instret"] - new["roi_instret"]
    require(gained > 0 and new["roi_custom_executions"] - old["roi_custom_executions"] == gained
            and delta == sum((len(s["stock_pcs"]) - 1) * s["roi_hits"] for s in added),
            "Retirement reduction differs from the complete added-site count")
    def modeled_saved(sites):
        return sum(estimated_cycles_saved(s["formula"], len(s["stock_pcs"]),
                                          (len(s["stock_pcs"]) - 1) * s["roi_hits"]) for s in sites)
    stock = control["software_control"]
    projected = stock["control"]["window_cycles"] - modeled_saved(stock_sites)
    prior_projection = control["projection"]
    require(projected == prior_projection["combined_cycles"] - modeled_saved(added),
            "Stock-relative and incremental cycle models disagree")
    clock = min(1, prior_projection["singleton_median_mhz"] / prior_projection["stock_median_mhz"])
    return {"program": PROGRAM, "physical_core": manifest["id"], "hardware_builds": 0,
            "integrated_cycles_measured": None, "optimized_stock": control["software_control"]["control"],
            "projection": {"cycles": projected, "additional_cycles_saved": modeled_saved(added),
                           "clock_ratio_from_archive": clock, "integrated_lut_delta_from_archive":
                           prior_projection["integrated_lut_delta_from_archived_singleton"],
                           "speedup_vs_optimized_stock": stock["control"]["window_cycles"] / projected * clock,
                           "speedup_vs_original_stock": stock["stock"]["window_cycles"] / projected * clock},
            "old_sites": len(previous_sites), "old": old, "early_sites": len(early_sites), "early": new,
            "site_coverage": stock_sites,
            "added_sites": added, "extra_roi_custom_executions": gained, "roi_instret_reduction": delta,
            "surviving_effects_scope": "Ordered loads, stores and conditional branch outcomes in full commit streams. Data section relocation, saved return PCs and authenticated retirement marker stores are normalized.",
            "firmware": {"spike": {"elf_sha256": file_digest(elf), "flat_sha256": sha256(image).hexdigest()},
                         "pico": {"elf_sha256": file_digest(pico), "flat_sha256": sha256(pico_image).hexdigest()}},
            "inputs_sha256": {"software_receipt": file_digest(control_receipt),
                              "firmware_receipt": file_digest(reference_receipt),
                              "extension": file_digest(args.extension), "spike": file_digest(args.spike)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("control", "reference", "work", "cross", "embench", "spike", "extension", "yosys"):
        parser.add_argument("--" + key, type=lambda path: Path(path).resolve(), required=True)
    print(json.dumps(audit(parser.parse_args()), indent=2, allow_nan=False))
