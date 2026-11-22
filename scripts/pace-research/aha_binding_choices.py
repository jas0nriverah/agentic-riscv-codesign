"""Rank ten AHA core requests using pre-build area forecasts and fully reconciled firmware sites."""

import argparse
from collections import Counter
import json
from pathlib import Path
from struct import iter_unpack

from aha_bound_firmware import ARCHIVE, FLAGS, PROGRAM, ROOT, require, run, symbols
from crc32_retained_placement import selection
from hw.engine.asmscan import scan
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.rewrite import write
from hw.isaforge.formula_equivalence import FormulaMatcher, REGISTER_BINDINGS


def order(candidates, cap, *, bound):
    def priority(row):
        point = row["predicted_integrated_lut4"]
        stats = row["merged" if bound else "original"]
        overshoot = max(0, point - cap) if point is not None else 0
        return overshoot, -stats["modeled_cycles_saved"], -stats["retired_saved"], row["formula"]
    return sorted(candidates, key=priority)


def choices(raw, out, cross, embench, yosys, stock_identity, *, program=PROGRAM, application="mont64",
            early_input_capture=False, site_detail=False, full_pool=False):
    from hw.engine.units import plan

    require(not any(out.iterdir()), "Expected empty scratch output")
    # Only the previously acquired stock software and its ordered trace enter the site join.
    receipt = json.loads(stock_identity.read_bytes())
    require(set(receipt) == {"program", "stock_flat_sha256", "stock_roi_pcs_sha256", "stock_cpu"}
            and receipt["program"] == program and receipt["stock_cpu"]["exit_word"] == 1
            and receipt["stock_cpu"]["error"] is None, "Expected a stock-only AHA measurement")
    stock = (raw / "stock-pico.bin").read_bytes()
    trace = (raw / "stock.pcs").read_bytes()
    require(ARCHIVE.digest(stock) == receipt["stock_flat_sha256"]
            and ARCHIVE.digest(trace) == receipt["stock_roi_pcs_sha256"], "Stock binary or trace differs")
    require(len(trace) == (receipt["stock_cpu"]["instret"] - 1) * 4, "Stock trace does not cover the measured ROI")
    runs = Counter(pc for (pc,) in iter_unpack("<I", trace))
    flags = [*FLAGS, "-I", str(embench / "support")]
    prefix = str(cross / "riscv-none-elf-")
    files = [str(raw / (name + ".s")) for name in ("embench-hooks", "main", "beebsc", application)]
    scanned = {f: scan(f, str(out), prefix, flags) for f in files}
    inventory = [ARCHIVE.Candidate(r["program"], r["formula"], ARCHIVE.candidate_id(r["program"], r["formula"]),
                                   int(r["rank"]), int(r["placeable_sites_executed"]), int(r["placeable_saved"]),
                                   None, int(r["size"]))
                 for r in ARCHIVE.rows(ARCHIVE.RESULTS / "placeability.csv") if r["program"] == program]
    members = inventory if full_pool else ARCHIVE.shortlist(inventory)[program]
    all_targets = sorted((c for c in inventory if full_pool or c.executed_sites),
                         key=lambda c: (c.finder_rank, c.formula))
    physical = {selection.singleton_id(c.formula): c.formula for c in members}
    matcher = FormulaMatcher(physical, yosys=yosys, bindings=REGISTER_BINDINGS)
    targets = {core: [] for core in physical}
    unknown = []
    for target in all_targets:
        seen = set()
        result = matcher.match(target.formula)
        if full_pool:
            unknown.extend({"target": target.formula, "build": hit.core_id, "binding": hit.binding}
                           for hit in result.unknown)
        for hit in result.matches:
            if hit.core_id not in seen:
                targets[hit.core_id].append(dict(formula=target.formula, size=target.size, binding=hit.binding))
                seen.add(hit.core_id)
    fold = json.loads((ROOT / "results/pace-cycle-selection/folds.json").read_bytes())[program]
    points = selection.model_points()
    pool = []
    for candidate in selection.corrected(members, points, fold["median_offset"]):
        m = plan([{"formula": candidate.formula, "size": candidate.size}], True)
        sites, edits, _ = rewrite_bound(files, m, targets[m["id"]], str(out), prefix, flags, scanned, yosys=yosys,
                                        early_input_capture=early_input_capture)
        for f in files:
            write(f, str(out), edits)
        marked = [out / (Path(f).stem + ".marked.s") for f in files]
        elf = out / "marked.elf"
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            raw / "pico-startup.o", *marked, "-lm", "-o", elf)
        flat = out / "marked.bin"
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        require(flat.read_bytes() == stock, "Labels changed the stock binary")
        addresses, _ = symbols(elf, prefix)
        seen = set()
        cycle_gain = retired = hits = 0
        by_formula = Counter()
        captured_sites = []
        overlaps = []
        static_sites = executed_sites = 0
        formula_sites = Counter()
        for s in sites:
            if s["status"] != "fused":
                if site_detail and any(reason.startswith("overlaps a fused site") for reason in s["reasons"]):
                    pcs = [addresses[label] for label in s["labels"]]
                    if runs[pcs[0]] and all(runs[pc] == runs[pcs[0]] for pc in pcs):
                        overlaps.append({"formula": s["formula"], "pcs": pcs, "executions": runs[pcs[0]]})
                continue
            pcs = [addresses[label] for label in s["labels"]]
            count = runs[pcs[0]]
            require(not seen.intersection(pcs) and all(runs[pc] == count for pc in pcs),
                    "Invalid source overlap or trace join")
            seen.update(pcs)
            static_sites += 1
            executed_sites += bool(count)
            if count:
                formula_sites[s["formula"]] += 1
            gain = (len(pcs) - 1) * count
            cycle_gain += estimated_cycles_saved(s["formula"], len(pcs), gain)
            retired += gain
            by_formula[s["formula"]] += count
            hits += count
            if site_detail and s.get("early_input_capture") and count:
                captured_sites.append({"formula": s["formula"], "pcs": list(map(hex, pcs)), "executions": count})
        old = {"modeled_cycles_saved": estimated_cycles_saved(candidate.formula, candidate.size, candidate.saved),
               "retired_saved": candidate.saved}
        if len(targets[m["id"]]) == 1 and not early_input_capture:
            require((cycle_gain, retired) == (old["modeled_cycles_saved"], old["retired_saved"]),
                    "Single-target replay differs from frozen input")
        pool.append({"formula": candidate.formula, "build": m["id"],
                     "candidate_id": candidate.identity, "original": old,
                     "predicted_integrated_lut4": candidate.integrated_prediction,
                     "merged": {"modeled_cycles_saved": cycle_gain, "retired_saved": retired, "executions": hits,
                                "by_logical_formula": dict(by_formula)}})
        if site_detail:
            pool[-1]["capture_sites"] = captured_sites
            pool[-1]["overlapping_targets"] = [
                {**o, "pcs": list(map(hex, o["pcs"])), "all_members_already_used": seen.issuperset(o["pcs"])}
                for o in overlaps]
        if full_pool:
            pool[-1].update(finder_rank=candidate.finder_rank, size=candidate.size,
                            original_executed_sites=candidate.executed_sites,
                            byte_identical_marked_stock=True, static_sites=static_sites,
                            executed_sites=executed_sites, executed_sites_by_logical_formula=dict(formula_sites),
                            proved_targets=targets[m["id"]])
    program_label = "AHA" if program == PROGRAM else program
    return {"program": program, "protocol": f"Retrospective prebuild replay on the original {program_label} firmware. "
            "Target priority uses original finder rank. Predicted over-cap cost, modeled cycles, retired savings, "
            "then formula order the physical singletons. One request builds one physical instruction.",
            "model_source": f"{selection.MODEL_REV}:{selection.MODEL}", "held_out_median_offset": fold["median_offset"],
            "stock_flat_sha256": ARCHIVE.digest(stock), "roi_pcs_sha256": ARCHIVE.digest(trace), "candidates": pool,
            **({"unresolved_binding_proofs": unknown} if full_pool else {}),
            "prefixes": [{"cap": cap, "build_allowance": n, "single_formula": [r["build"] for r in order(pool, cap, bound=False)[:n]],
                          "proved_binding": [r["build"] for r in order(pool, cap, bound=True)[:n]]}
                         for cap in ARCHIVE.CAPS for n in (1, 3)]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("raw", "out", "cross", "embench", "yosys", "stock-identity"):
        p.add_argument("--" + key, type=lambda value: Path(value).resolve(), required=True)
    p.add_argument("--full-pool", action="store_true", help="Include every archived physical candidate and logical target.")
    print(json.dumps(choices(**vars(p.parse_args())), indent=2, allow_nan=False))
