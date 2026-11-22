"""Reconcile the three frozen full-pool first-request changes without candidate simulation."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from statistics import median
from struct import iter_unpack, unpack_from

from aha_bound_firmware import ARCHIVE, FLAGS, ROOT, require, run, symbols, verify_assembly_tools
from hw.engine.asmscan import ABI, scan
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.rewrite import write
from hw.engine.route_gate import feasible_score, read_stock_baseline
from prove_aha_engine import archived_source
from stock_double import BASE, linked_layout

STUDY = ROOT / "results/cpu-node-pace/open-inventory"
SOFTWARE = STUDY.parent / "software"
ARCHIVE_REVISION = "07d32f3e5d3eb78efdff020b9bf20faaee94bcd0"
ARCHIVED_FIELDS = ("file", "slot", "formula", "function", "lines", "root_line", "original", "fused",
                   "placed_at", "placed_line", "pcs", "runs")
OPCODE_MATCH = 0x0400000b


def read(path):
    return json.loads(path.read_bytes())


def chosen():
    rerank = read(STUDY / "base217-rerank.json")
    cases = {}
    for program, data in rerank["programs"].items():
        changed = []
        for mode in ("ordinary", "early"):
            changed.append([(r["cap"], r["archived_ridge"][0], r["base217"][0])
                            for r in data["placement_modes"][mode]["decisions"] if r["first_changed"]])
        require(changed[0] == changed[1], f"Placement modes disagree for {program}")
        if changed[0]:
            [cases[program]] = changed[0]
    require(set(cases) == {"crc32", "edn", "wikisort"}, "Changed request set differs")
    return cases


def history(program, core, cap):
    path = f"hw/engine/results/builds/{core}.json"
    baseline = read_stock_baseline(ROOT / "hw/results/baseline.csv", program)
    archive = (ROOT / path).read_bytes()
    require(archive == archived_source(ARCHIVE_REVISION, path), f"Unmatched archive {core}")
    report = json.loads(archive)
    area = report["luts"]["delta"]
    feasible_score(report, baseline, program, area)
    result = report["programs"][program]
    [score] = [row for row in report["rows"] if row["benchmark"] == program]
    require(score["candidate_id"] == ARCHIVE.candidate_id(program, report["slots"][0]["formula"])
            and abs(median(report["fmax_mhz"]["per_seed"].values()) - report["fmax_mhz"]["median"]) <= 0.0051,
            f"Different archived candidate or route median {core}")
    facts = {"archive_sha256": ARCHIVE.digest(archive), "lut4_delta": area, "within_cap": area <= cap,
             "stock_mhz": float(baseline["fmax_mhz"]), "routed_median_mhz": report["fmax_mhz"]["median"],
             "stock_period_ns": score["baseline_period_ns"], "used_period_ns": score["candidate_period_ns"],
             "archived_program_cycles": result["cycles"], "archived_score": score["speedup"]}
    return report, facts


def link(raw, folder, files, role, prefix):
    elf = folder / f"{role}.elf"
    run(prefix + "gcc", *FLAGS, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
        raw / "pico-startup.o", *files, "-lm", "-o", elf)
    flat = folder / f"{role}.bin"
    run(prefix + "objcopy", "-O", "binary", elf, flat)
    return elf, flat.read_bytes()


def opcode(line):
    dest, a, b = line.removeprefix(".insn r 0x0b, 0, 2, ").split(", ")
    return OPCODE_MATCH | (ABI.index(dest) << 7) | (ABI.index(a) << 15) | (ABI.index(b) << 20)


def site_signatures(sites):
    return sorted(json.dumps({key: site[key] for key in ARCHIVED_FIELDS}, sort_keys=True) for site in sites)


def program_replay(program, case, args):
    cap, ridge, base = case
    raw = args.retained / program
    trace = (raw / "stock.pcs").read_bytes()
    inv = read(STUDY / f"{program}.json")
    original = (raw / "stock-pico.bin").read_bytes()
    require(inv["configuration"] == ARCHIVE.CONFIG and ARCHIVE.digest(trace) == inv["stock_roi_pcs_sha256"]
            and len(trace) // 4 + 1 == inv["stock_cpu"]["instret"]
            and ARCHIVE.digest(original) == inv["stock_flat_sha256"], "Wrong retained stock image or trace")
    for name, digest in inv["retained_source_sha256"].items():
        require(ARCHIVE.digest((raw / name).read_bytes()) == digest, f"Unmatched retained file {name}")
    rows = {row["build"]: row for row in inv["candidates"]}
    output = {"cap": cap, "ridge_first": ridge, "base217_first": base, "stock_cycles": inv["stock_cpu"]["window_cycles"],
              "stock_trace_sha256": inv["stock_roi_pcs_sha256"], "cores": {}}
    prefix = str(args.cross / "riscv-none-elf-")
    source = "libedn" if program == "edn" else "libwikisort"
    files = [str(raw / f"{name}.s") for name in ("embench-hooks", "main", "beebsc", source)]
    runs = Counter(pc for (pc,) in iter_unpack("<I", trace))
    scans = {f: scan(f, str(args.work), prefix, FLAGS) for f in files}
    for core in (ridge, base):
        prior, facts = history(program, core, cap)
        row = rows[core]
        require(prior["slots"][0]["formula"] == row["formula"], f"Unmatched input {core}")
        folder = args.work / f"{program}-{core}"
        folder.mkdir()
        current = []
        for mode in ("ordinary", "early"):
            sites, edits, _ = rewrite_bound(files, prior, row["proved_targets"], str(folder), prefix, FLAGS, scans,
                                            early_input_capture=mode == "early", yosys=args.yosys)
            current.append([(s["file"], s["formula"], s["lines"], s["placed_line"], s["fused"], s["labels"])
                            for s in sites if s["status"] == "fused"])
        require(current[0] == current[1], f"Fused sites differ between placement modes for {core}")
        for f in files:
            write(f, folder, edits)
        marked, stock = link(raw, folder, [folder / (Path(f).stem + ".marked.s") for f in files], "marked", prefix)
        require(stock == original, "Markers changed stock program")
        addresses, _ = symbols(marked, prefix)
        by_formula = Counter()
        joined, gains = [], {}
        for site in sites:
            if site["status"] != "fused":
                continue
            pcs = [addresses[label] for label in site["labels"]]
            count = runs[pcs[0]]
            require(all(runs[pc] == count for pc in pcs), "Stock site member counts differ")
            by_formula[site["formula"]] += count
            joined.append({**site, "pcs": [hex(pc) for pc in pcs], "runs": count,
                           "stock_words": [f"{unpack_from('<I', stock, pc - BASE)[0]:#010x}" for pc in pcs]})
        require(len(joined) == row["early"]["static_sites"]
                and sum(bool(s["runs"]) for s in joined) == row["early"]["executed_sites"]
                and +by_formula == Counter(row["early"]["by_logical_formula"]), "Run counts differ from full-pool replay")
        require(sum((len(s["pcs"]) - 1) * s["runs"] for s in joined) == row["early"]["retired_saved"],
                "Retirement saving differs from full-pool replay")
        facts.update({"sites": [{key: s[key] for key in (*ARCHIVED_FIELDS, "stock_words", "physical_binding")}
                                for s in joined], "cold_fused_sites": sum(not s["runs"] for s in joined)})
        if program == "edn":
            expected = [s for s in prior["programs"][program]["sites"] if s["status"] == "fused"]
            equal = site_signatures(expected) == site_signatures(joined)
            facts["archive_fused_sites"] = len(expected)
            facts["archive_cold_fused_sites"] = sum(not s["runs"] for s in expected)
            for f in files:
                # A label on each custom word certifies its linked position without affecting bytes.
                path = folder / (Path(f).stem + ".fused.s")
                seq = iter(sorted((s for s in joined if s["file"] == Path(f).name), key=lambda s: s["placed_line"]))
                annotated = []
                for line in path.read_text().splitlines(keepends=True):
                    if line.lstrip().startswith(".insn r"):
                        s = next(seq)
                        require(line.strip().startswith(s["fused"] + "\t# fused:"), "Custom assembly differs")
                        annotated.append(f"linked_{s['labels'][0]}:\n")
                    annotated.append(line)
                require(next(seq, None) is None, "Missing emitted custom instruction")
                path.write_text("".join(annotated))
            elf, fused = link(raw, folder, [folder / (Path(f).stem + ".fused.s") for f in files], "fused", prefix)
            linked, _ = symbols(elf, prefix)
            size = linked_layout(elf, prefix + "readelf")[0]["size"]
            actual = {BASE + 4*i: word for i, (word,) in enumerate(iter_unpack("<I", fused[:size]))
                      if word & 0x7f == 0x0b}
            planned = {linked[f"linked_{s['labels'][0]}"]: opcode(s["fused"]) for s in joined}
            require(actual == planned, "Linked custom operands, PCs or slot encodings differ")
            facts.update({"fused_flat_sha256": ARCHIVE.digest(fused), "new_fused_matches_archived_sites": equal,
                          "linked_custom_words": [[hex(pc), f"{word:#010x}"] for pc, word in sorted(actual.items())],
                          "transferable_archived_score": facts["archived_score"] if equal else None,
                          "transferable_archived_cycles": facts["archived_program_cycles"] if equal else None,
                          "new_measured_cycles": None})
        else:
            for s in joined:
                formula, n, count = s["formula"], len(s["pcs"]), s["runs"]
                if count:
                    gains[formula] = gains.get(formula, 0) + estimated_cycles_saved(
                        formula, n, (n - 1) * count, upper_bound=True)
            saving = sum(gains.values())
            stock_cycles = output["stock_cycles"]
            best_possible_cycles = stock_cycles - saving
            require(0 < best_possible_cycles <= stock_cycles, "Invalid WikiSort projected cycles")
            facts.update({"model_upper_cycles_saved_by_logical_formula": gains, "model_upper_cycles_saved": saving,
                          "model_lower_cycles": best_possible_cycles, "model_stock_clock_score": stock_cycles / best_possible_cycles,
                          "model_clock_adjusted_score_vs_stock": stock_cycles / best_possible_cycles
                          * facts["stock_period_ns"] / facts["used_period_ns"],
                          "measured_bound_cycles": None})
        output["cores"][core] = facts
    return output


def replay(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Use one CPU and empty scratch")
    verify_assembly_tools(args.cross, args.yosys)
    cases = chosen()
    crc = read(STUDY / "crc32-binding.json")
    cap, ridge, base = cases["crc32"]
    require((ridge, base) == (crc["ranks"]["resource_ridge"][str(cap)][0],
                               crc["ranks"]["mixed_base217"][str(cap)][0])
            and crc["proof"]["reset_outputs_and_next_state_proved"], "Missing CRC32 changed-request proof")
    edn = program_replay("edn", cases["edn"], args)
    wiki = program_replay("wikisort", cases["wikisort"], args)
    software = read(SOFTWARE / "wikisort-divmask.json")["measurements"]["masked"]["cpu"]
    require(software["exit_word"] == 1 and software["error"] is None, "Unverified WikiSort software baseline")
    wiki["faster_verified_stock_software_cycles"] = software["window_cycles"]
    wiki["faster_verified_stock_software_score"] = wiki["stock_cycles"] / software["window_cycles"]
    for facts in wiki["cores"].values():
        facts["model_stock_clock_score_vs_faster_software"] = (
            facts["model_stock_clock_score"] / wiki["faster_verified_stock_software_score"])
        facts["model_clock_adjusted_score_vs_faster_software"] = (
            facts["model_clock_adjusted_score_vs_stock"] / wiki["faster_verified_stock_software_score"])
    sources = (STUDY / "base217-rerank.json", STUDY / "edn.json", STUDY / "wikisort.json",
               SOFTWARE / "wikisort-divmask.json", ROOT / "hw/results/baseline.csv")
    return {"schema": "isaforge.changed_first_requests.v1", "archive_revision": ARCHIVE_REVISION,
            "input_sha256": {str(path.relative_to(ROOT)): ARCHIVE.digest(path.read_bytes()) for path in sources},
            "new_candidate_simulations": 0, "new_maps": 0, "new_routes": 0,
            "crc32": {"cap": cap, "ridge_first": ridge, "base217_first": base,
                      "ridge_lut4_delta": crc["cores"][ridge]["integrated_delta"],
                      "ridge_rebound_inferred_score": crc["inferred_rebound_score"],
                      "ridge_rebound_measured_cycles": crc["measured_rebound_cycles"],
                      "base217_lut4_delta": crc["cores"][base]["integrated_delta"],
                      "base217_original_measured_score": crc["cores"][base]["original_score"],
                      "proof_sha256": ARCHIVE.digest((STUDY / "crc32-binding.json").read_bytes())},
            "edn": edn, "wikisort": wiki}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("retained", "cross", "work", "yosys"):
        parser.add_argument("--" + field, type=lambda value: Path(value).resolve(), required=True)
    print(json.dumps(replay(parser.parse_args()), indent=1, allow_nan=False))
