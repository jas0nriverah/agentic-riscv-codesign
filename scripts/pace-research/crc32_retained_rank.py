"""Compare the frozen selectors on all CRC32 candidates before opening any candidate build."""
import argparse
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from crc32_retained_placement import ARCHIVE, check, require, rewrite, selection, write


def stock_ranking(work, prefix, flags, files, scanned, counts, link):
    inventory = [c for c in ARCHIVE.public_inventory() if c.program == "crc32"]
    revised = []
    counts_by_candidate = []
    for candidate in inventory:
        plan = {"slots": [{"slot": 0, "funct3": 0, "formula": candidate.formula, "size": candidate.size}]}
        before, edits, _ = rewrite(files, plan, str(work), prefix, flags, scanned)
        after, _, _ = rewrite(files, plan, str(work), prefix, flags, scanned, retained_input_root=True)
        # Both modes label the same original words; only the separately emitted fused copies differ.
        for source in files:
            write(source, str(work), edits)
        symbols, _ = link([work / (Path(f).stem + ".marked.s") for f in files], "rank-marked")
        sites = []
        for original, changed in zip(before, after, strict=True):
            require(original["labels"] == changed["labels"] and original["lines"] == changed["lines"],
                    "Placement modes matched different source members")
            member_pcs = [symbols[label] for label in original["labels"]]
            root = member_pcs[original["lines"].index(original["root_line"])]
            if "fused" in (original["status"], changed["status"]):
                require(all(counts[pc] == counts[root] for pc in member_pcs), "Unequal member executions")
            require(original["status"] != "fused" or changed == original, "Existing placement changed")
            sites.append((counts[root], original["status"], changed["status"]))
        old = [n for n, previous, _ in sites if n and previous == "fused"]
        new = [n for n, _, current in sites if n and current == "fused"]
        require((len(old), sum(old) * (candidate.size - 1)) == (candidate.executed_sites, candidate.saved),
                f"Stock replay disagrees with archive for {candidate.formula}")
        updated = replace(candidate, executed_sites=len(new), saved=sum(new) * (candidate.size - 1))
        revised.append(updated)
        counts_by_candidate.append({"formula": candidate.formula, "candidate_id": candidate.identity,
                                    "default_sites": len(old), "retained_sites": len(new),
                                    "default_saved": candidate.saved, "retained_saved": updated.saved})
    offset, calibration = selection.overhead_fold("crc32", {c.formula for c in inventory},
            ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv"), selection.isolated_training_labels())
    points = selection.model_points()
    result = {}
    for name, candidates in (("default", inventory), ("retained", revised)):
        pool = selection.corrected(ARCHIVE.shortlist(candidates)["crc32"], points, offset)
        result[name] = {cap: {
            policy: [{"formula": c.formula, "candidate_id": c.identity, "saved": c.saved,
                      "estimated_cycles_saved": selection.estimated_cycles_saved(c.formula, c.size, c.saved),
                      "integrated_point": c.integrated_prediction}
                     for c in ARCHIVE.ranking(pool, policy, cap)[:3]]
            for policy in ("frequency", "integrated_cycle")} for cap in ARCHIVE.CAPS}
    return {"scope": "Pre-build CRC32 ranking. Each cap's one-request decision is the first item of its three-request prefix. Missing area points have zero overshoot in the frozen policy.",
            "configuration": ARCHIVE.CONFIG, "all_candidate_rows": len(inventory),
            "stock_marked_images_equal": len(inventory), "median_offset": offset,
            "calibration_cores_excluding_program_formulas": len(calibration), "placements": counts_by_candidate,
            "first_three_requests": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--embench", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        results = check(Path(tmp), args.prefix, args.embench.resolve(), args.observer.resolve(),
                        stock_audit=stock_ranking)
    selection.write_json(args.output, results)
