"""Recheck WikiSort hardware opportunities after the verified stack-pair deletion."""

import argparse
from array import array
from collections import Counter
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "src")]

import candidates as finder
from hw.engine.asmscan import scan
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.rewrite import rewrite
from measure_wikisort_software import FORMULA, digest, disassembly
import replay_cycle_selection as selection

RESULTS = ROOT / "results"
SOFTWARE = RESULTS / "selection-iterations/software/wikisort-stock-rewrite.json"
OBSERVER_PIN = RESULTS / "cpu-node-pace/cubic/cubic-stock-and-sites.json"
PROGRAM = "wikisort"
MAX_SIZE = 5
archive = selection.archive


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run(*command):
    return subprocess.check_output(command, cwd=ROOT, timeout=30)


def assembly_and_links(args, receipt):
    prefix = str(args.cross_bin / "riscv-none-elf-")
    tools = [Path(prefix + tool) for tool in ("gcc", "objcopy", "objdump", "nm")]
    tools.append(args.cross_bin.parent / "libexec/gcc/riscv-none-elf/15.2.0/cc1")
    for tool in tools:
        check(digest(tool) == receipt["tool_sha256"][tool.name], f"Tool pin differs: {tool.name}")
    embench = args.embench
    sources = [
        ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c",
        embench / "support/beebsc.c", embench / "src/wikisort/libwikisort.c",
    ]
    startup = ROOT / "hw/sw/startup.S"
    linker = ROOT / "src/spike-setup/memory-layout.ld"
    for source in [*sources, startup, linker]:
        check(digest(source) == receipt["source_sha256"][source.name], f"Source changed: {source.name}")
    cflags = [*receipt["flags"][:6], "-I", str(embench / "support")]
    work = args.work
    original = work / "stock"
    optimized = work / "software_only"
    original.mkdir()
    optimized.mkdir()
    assembly = {}
    for source in sources:
        path = original / (source.stem + ".s")
        run(prefix + "gcc", *cflags, "-S", source, "-o", path)
        assembly[source.stem] = path.read_text().splitlines(keepends=True)
    remove = set(receipt["site"]["deleted_assembly_lines"])
    program = assembly["libwikisort"]
    check([program[i - 1].strip().split() for i in sorted(remove)] ==
          [["addi", "sp,sp,-16"], ["addi", "sp,sp,16"]], "Expected the archived pair of stack adjustments")

    def link(folder, paths, name):
        elf, binary = folder / f"{name}.elf", folder / f"{name}.bin"
        run(prefix + "gcc", *cflags, "-nostartfiles", "-T", linker, startup, *paths, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, binary)
        return elf, binary

    def build(folder):
        paths = []
        scanned = {}
        marked = []
        source_labels = {}
        for index, (stem, source) in enumerate(assembly.items()):
            lines = source
            if folder == optimized and stem == "libwikisort":
                # Keep line coordinates identical for every source instruction that survives.
                lines = ["\n" if i in remove else line for i, line in enumerate(source, 1)]
            path = str(folder / (stem + ".s"))
            Path(path).write_text("".join(lines))
            paths.append(path)
            scanned[path] = scan(path, str(folder), prefix, cflags)
            labels = {line.number: f"ws_{index}_{line.number}"
                      for line in scanned[path] if line.isInstruction}
            source_labels[Path(path).name] = labels
            marked_path = folder / (stem + ".marked.s")
            marked_path.write_text("".join(
                (labels[i] + ":\n" if i in labels else "") + line
                for i, line in enumerate(lines, 1)
            ))
            marked.append(marked_path)

        elf, binary = link(folder, paths, "firmware")
        marked_elf, marked_binary = link(folder, marked, "marked")
        image_pin = "stock_binary_sha256" if folder == original else "edited_binary_sha256"
        disassembly_pin = "original_disassembly" if folder == original else "edited_disassembly"
        check(digest(binary) == digest(marked_binary) == receipt[image_pin]
              and disassembly(prefix + "objdump", elf) == receipt["site"][disassembly_pin],
              f"Qualified image or TestCompare disassembly differs: {folder.name}")
        names = {row[2]: int(row[0], 16) for line in run(prefix + "nm", marked_elf).decode().splitlines()
                 if len(row := line.split()) == 3}
        pcs = {file: {line: names[label] for line, label in labels.items()}
               for file, labels in source_labels.items()}
        return elf, binary, paths, scanned, names, pcs

    return prefix, cflags, {folder.name: build(folder) for folder in (original, optimized)}


def analyze(args, receipt, mode, build, prefix, cflags):
    elf, binary, paths, scanned, names, source_pcs = build
    trace = elf.with_suffix(".u32")
    observed = json.loads(run(args.observer, binary,
                              *(hex(names[n]) for n in ("tohost", "instret_start", "instret_stop")),
                              "20000000", trace))
    check(observed == receipt[mode] and observed["error"] is None and observed["exit_word"] == 1,
          f"Stock trace observer did not reproduce the verified counters: {mode}")
    pcs = array("I")
    pcs.frombytes(trace.read_bytes())
    if sys.byteorder != "little":
        pcs.byteswap()
    check(pcs.itemsize == 4 and len(pcs) == observed["instret"] - 1, f"Incomplete stock trace: {mode}")
    counts = Counter(pcs)
    starts = {pcs[0], pcs[-1] + 4}
    starts.update(current for previous, current in zip(pcs, pcs[1:]) if current != previous + 4)
    code = finder.readProgram(elf, prefix + "objdump")
    records = finder.extractCandidates(code, counts, starts, maxSize=MAX_SIZE)
    check(len({r["formula"] for r in records}) == len(records), f"Duplicate finder formula: {mode}")
    rows = []
    missed = Counter()
    for rank, record in enumerate(records, 1):
        formula, size = record["formula"], record["size"]
        slot = {"formula": formula, "slot": 0, "funct3": 0, "size": size}
        sites, _, _ = rewrite(paths, {"slots": [slot]}, str(elf.parent), prefix, cflags, scanned)
        finder_sites = {
            tuple(int(pc, 16) for pc in site["pcs"]): site for site in record["occurrences"]
        }
        observed_pcs = set()
        credited = []
        for site in sites:
            members = tuple(source_pcs[site["file"]][line] for line in site["lines"])
            target = finder_sites.get(members)
            if target is None:
                if site["status"] == "fused":
                    missed["legal_with_executed_root_without_finder_tuple" if counts[members[-1]] else
                           "legal_with_unexecuted_root"] += 1
                continue
            check(members not in observed_pcs and all(counts[pc] == target["blockRuns"] for pc in members),
                  f"Source match is ambiguous or trace count differs for {formula}")
            observed_pcs.add(members)
            if site["status"] == "fused":
                check(len(members) == size and target["size"] == size, f"Candidate size differs for {formula}")
                credited.append({"source_file": site["file"], "source_lines": site["lines"],
                                 "pcs": [hex(pc) for pc in members], "runs": target["blockRuns"]})
            else:
                missed["finder_tuple_rejected_by_rewriter"] += 1
        missed["finder_tuple_without_source_match"] += len(finder_sites) - len(observed_pcs)
        runs = sum(site["runs"] for site in credited)
        rows.append({"formula": formula, "finder_rank": rank, "finder_saved": record["saved"],
                     "finder_sites": record["places"], "size": size, "placeable_sites": len(credited),
                     "placeable_saved": runs * (size - 1), "credited_sites": credited})
    return {
        "binary_sha256": digest(binary), "stock_pc_trace_sha256": digest(trace),
        "counters": observed, "finder_formulas": len(rows),
        "placeable_formulas": sum(row["placeable_sites"] > 0 for row in rows),
        "abstentions_and_unmatched_memberships": missed, "rows": rows,
    }


def cache_only_points(pool):
    import exact_cache

    predict = exact_cache.predict
    model = predict.load("base")
    columns, index, source_hashes = exact_cache.load_index(model)
    requests = [exact_cache.candidate(PROGRAM, c.formula) for c in pool]
    hits = [row for row in requests if row["formula"] in index]
    check(bool(hits), "No verified release descriptors for the edited shortlist")
    matrix = predict.matrix(hits, exact_cache.resolve(hits, columns, index))
    scores, _ = predict.predict(hits, matrix, "base", {"base": model})
    return {row["candidate_id"]: row["predicted_lut4"] for row in scores}, {
        "source": "release_exact_cache", "shortlist_formulas": len(requests), "verified_cache_hits": len(hits),
        "missing_candidate_ids": [row["candidate_id"] for row in requests if row["formula"] not in index],
        "model_artifact_sha256": predict.MODELS["base"][0], "model_metadata_sha256": predict.MODELS["base"][1],
        "frozen_descriptor_sources_sha256": source_hashes, "native_extractions": 0,
    }


def rank_comparison(modes, with_base217):
    frozen = selection.model_points()
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    # Exclude all identities observed in either link so the two rankings share one calibration.
    formulas = {row["formula"] for mode in modes.values() for row in mode["rows"]}
    offset, support = selection.overhead_fold(PROGRAM, formulas, sweep, selection.isolated_training_labels())
    archived_fold = json.loads((RESULTS / "pace-cycle-selection/folds.json").read_text())[PROGRAM]
    check((offset, support) == (archived_fold["median_offset"], archived_fold["training_cores"]),
          "Held-out WikiSort offset or calibration core set differs from archive")
    baseline = modes["software_only"]["counters"]["window_cycles"]
    for name, mode in modes.items():
        current = mode["counters"]["window_cycles"]
        inventory = [
            archive.Candidate(PROGRAM, row["formula"], archive.candidate_id(PROGRAM, row["formula"]),
                              row["finder_rank"], row["placeable_sites"], row["placeable_saved"],
                              None, row["size"])
            for row in mode["rows"]
        ]
        pool = selection.corrected(archive.shortlist(inventory)[PROGRAM], frozen, offset)

        def describe(c):
            cycles = estimated_cycles_saved(c.formula, c.size, c.saved)
            candidate_cycles = current - cycles
            return {
                "formula": c.formula, "candidate_id": c.identity, "finder_rank": c.finder_rank,
                "placeable_sites": c.executed_sites, "saved_instructions": c.saved,
                "estimated_cycles_saved": cycles, "frozen_integrated_lut4_delta": c.integrated_prediction,
                "stock_clock_speedup_over_own_image": current / candidate_cycles,
                "stock_clock_speedup_over_software_only": baseline / candidate_cycles,
                "break_even_clock_ratio_against_software_only": candidate_cycles / baseline,
                "break_even_clock_loss_fraction_against_software_only": (baseline - candidate_cycles) / baseline,
            }

        mode["shortlist"] = [describe(c) for c in pool]
        mode["three_request_prefixes"] = {
            str(cap): {policy: [describe(c) for c in archive.ranking(pool, policy, cap)[:3]]
                       for policy in ("frequency", "integrated_cycle")}
            for cap in archive.CAPS
        }
        cycle_best = max((c for c in inventory if c.executed_sites),
                         key=lambda c: estimated_cycles_saved(c.formula, c.size, c.saved))
        mode["all_placeable_cycle_leader"] = describe(
            selection.corrected([cycle_best], frozen, offset)[0]
        )
        if with_base217 and name == "software_only":
            points, provenance = cache_only_points(pool)
            base_pool = selection.corrected(pool, points, offset)
            for cap in archive.CAPS:
                choices = archive.ranking(base_pool, "integrated_cycle", cap)[:3]
                mode["three_request_prefixes"][str(cap)]["base217_cache_only"] = [
                    {**describe(c), "base217_isolated_lut4": points.get(c.identity)} for c in choices
                ]
            mode["base217_provenance"] = provenance

    # Reveal historical original-firmware area only after ordering the requests.
    measured = {row["formula"]: row for row in sweep if row["program"] == PROGRAM and row["status"] == "ok"
                and all(row[key] == "True" for key in ("verified", "micro_ok", "stock_unchanged"))}
    for mode in modes.values():
        for order in mode["three_request_prefixes"].values():
            for row in (row for choices in order.values() for row in choices):
                label = measured.get(row["formula"])
                row["historical_original_image_area"] = (
                    {"integrated_lut4_delta": int(label["lut_delta"]), "build": Path(label["build"]).name}
                    if label is not None else None
                )
    return {"median_offset": offset, "calibration_builds": [pair["build"] for pair in support],
            "matches_archived_wikisort_fold": True}


def source_memberships(mode):
    return {
        (row["formula"], site["source_file"], tuple(site["source_lines"])): site["runs"]
        for row in mode["rows"] for site in row["credited_sites"]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cross-bin", "embench", "observer", "work", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--with-base217", action="store_true",
                        help="Score the edited shortlist using authenticated release vectors and the frozen base model")
    args = parser.parse_args()
    check(len(os.sched_getaffinity(0)) == 1, "Pin the stock observer and ranking to one allocated CPU")
    for name in ("cross_bin", "embench", "observer", "work"):
        setattr(args, name, getattr(args, name).resolve())
    args.work.mkdir()
    receipt = json.loads(SOFTWARE.read_text())
    observer_pin = json.loads(OBSERVER_PIN.read_text())["stock_observer"]["observer_executable_sha256"]
    check(digest(args.observer) == observer_pin, "Stock observer does not match the pinned executable")
    prefix, flags, builds = assembly_and_links(args, receipt)
    modes = {name: analyze(args, receipt, name, build, prefix, flags) for name, build in builds.items()}
    calibration = rank_comparison(modes, args.with_base217)
    before, after = (source_memberships(modes[key]) for key in ("stock", "software_only"))
    removed = before.keys() - after.keys()
    historical = {r["formula"]: r for r in archive.rows(archive.RESULTS / "placeability.csv")
                  if r["program"] == PROGRAM}
    original = {r["formula"]: r for r in modes["stock"]["rows"]}
    optimized = {r["formula"]: r for r in modes["software_only"]["rows"]}
    shared = original.keys() & historical.keys()
    selection.write_json(args.output, {
        "schema": "isaforge.wikisort_after_software.v1",
        "scope": "Stock PicoRV32 traces on matched flat images and singleton source legality. "
                 "Ranks use the default rewriter and frozen integrated correction. Prefixes order separate "
                 "singleton opportunities with independently modeled cycles. No candidate hardware runs.",
        "software_receipt_sha256": digest(SOFTWARE), "stock_observer_sha256": observer_pin,
        "finder_max_size": MAX_SIZE, "hardware_opportunities_charged": 0, "new_model_fits": 0,
        "software_cycles_saved": receipt["cycles_saved"], "software_instructions_saved": receipt["instret_saved"],
        "verified_deletion_formula": FORMULA, "frozen_area": calibration,
        "historical_stock_comparison": {
            "historical_formula_count": len(historical), "shared_formulas": len(shared),
            "shared_formulas_with_changed_placement_saved": [
                formula for formula in sorted(shared)
                if original[formula]["placeable_saved"] != int(historical[formula]["placeable_saved"])
            ],
        },
        "finder_formula_change": {"removed": sorted(original.keys() - optimized.keys()),
                                  "new": sorted(optimized.keys() - original.keys())},
        "source_site_alignment": {
            "removed": [{"formula": formula, "file": file, "lines": lines, "stock_runs": before[(formula, file, lines)]}
                        for formula, file, lines in sorted(removed)],
            "new_count": len(after.keys() - before.keys()),
            "surviving_count": len(before.keys() & after.keys()),
            "changed_run_counts": sum(before[key] != after[key] for key in before.keys() & after.keys()),
        },
        "modes": modes,
    })


if __name__ == "__main__":
    main()
