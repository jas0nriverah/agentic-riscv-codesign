import argparse
import json
import os
import sys

# main's candidate finder and decoder, imported unmodified, so each site is exactly one it counted
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
import candidates as finder  # noqa: E402


def sites(trace, elf, prefix, max_size=5, unary_max_size=None):
    # Use the same decoder, trace window and block boundaries as extraction.
    runs, starts = finder.readTrace(trace)
    program = finder.readProgram(elf, objdump=prefix + "objdump")
    out = {}
    for block in finder.findBlocks(program, starts):
        if runs[block[0]] == 0:
            continue
        sources = finder.findSources(block, program)
        lastWrites = finder.findLastWrites(block, program)
        users = finder.findUsers(sources)
        for candidate in finder.potentialWithUnary(block, program, sources, max_size, unary_max_size):
            if finder.followsRules(candidate, block, program, sources, lastWrites, users):
                formula = finder.describe(candidate, block, program, sources)
                out.setdefault(formula, []).append({"pcs": sorted(block[i] for i in candidate),
                                                    "root": block[max(candidate)], "runs": runs[block[0]]})
    return out, runs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("trace")
    parser.add_argument("elf")
    parser.add_argument("candidates")
    parser.add_argument("out")
    parser.add_argument("--prefix", default="riscv-none-elf-")
    parser.add_argument("--max-size", type=int, default=5)
    parser.add_argument("--unary-max-size", type=int, choices=range(2, 12), metavar="2..11")
    args = parser.parse_args()
    found, runs = sites(args.trace, args.elf, args.prefix, args.max_size, args.unary_max_size)

    # the sites must add up to exactly what the finder reported, or they aren't its sites
    reported = {c["formula"]: c for c in json.load(open(args.candidates))}
    for formula, entry in reported.items():
        size = entry["size"]
        saved = sum((size - 1) * s["runs"] for s in found.get(formula, []))
        if saved != entry["saved"] or len(found.get(formula, [])) != entry["places"]:
            sys.exit(f"{formula}: sites give saved {saved}, places {len(found.get(formula, []))}; "
                     f"the finder reported {entry['saved']}, {entry['places']}")
        if "occurrences" in entry:
            expected = sorted((tuple(int(pc, 16) for pc in occ["pcs"]), occ["blockRuns"])
                              for occ in entry["occurrences"])
            actual = sorted((tuple(site["pcs"]), site["runs"]) for site in found.get(formula, []))
            if actual != expected:
                sys.exit(f"{formula}: stock PC membership or execution counts differ from inventory")
    with open(args.out, "w") as f:
        json.dump({"sites": found, "runs": {f"{pc:#x}": n for pc, n in runs.items()}}, f)
    print(f"{len(found)} formulas, {sum(len(v) for v in found.values())} sites; all match {args.candidates}")


if __name__ == "__main__":
    main()
