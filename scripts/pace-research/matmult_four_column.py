"""Replay two- and four-column matmult-int firmware with the retained stock observer."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from resource import RUSAGE_CHILDREN, RUSAGE_SELF, getrusage
from time import monotonic

from matmult_software import (
    COMMIT, DECODE_MASK, FLAGS, KERNEL, MATRIX_SIZE, MUL, OBSERVER, PAIR,
    RDINSTRET, RDINSTRET_MASK, REG, REPETITIONS, RESULTS, SOURCE, STORE, WORD,
    compile_program, file_digest, model, require, run, run_spike, verify_assembly_tools,
)

PROTOCOL = RESULTS / "software/matmult-four-column.protocol.json"
PROTOCOL_SHA256 = "18330bcd333ce916fe9af40620ce17d7273d7684fe4f8c0fc59a84b985686a13"
FOUR_COLUMNS = """/* The benchmark owns three separate buffers. Share the load from A
   across four dot products. */
static void __attribute__ ((noinline, noclone))
multiply_benchmark (const matrix A, const matrix B, long (*restrict Res)[UPPERLIMIT])
{
  for (int row = 0; row < UPPERLIMIT; row++)
    for (int col = 0; col < UPPERLIMIT; col += 4)
      {
        long first = 0, second = 0, third = 0, fourth = 0;
        for (int index = 0; index < UPPERLIMIT; index++)
          {
            long a = A[row][index];
            first += a * B[index][col];
            second += a * B[index][col + 1];
            third += a * B[index][col + 2];
            fourth += a * B[index][col + 3];
          }
        Res[row][col] = first;
        Res[row][col + 1] = second;
        Res[row][col + 2] = third;
        Res[row][col + 3] = fourth;
      }
}

"""


def audit(trace, labels, columns):
    _, inputs, expected_output = model(False)
    size = MATRIX_SIZE
    words = size ** 2
    groups = []
    for row in range(size):
        for col in range(0, size, columns):
            for index in range(size):
                lhs = inputs["ArrayA"][4 * (row * size + index)]
                rhs = [inputs["ArrayB"][4 * (index * size + col + lane)] for lane in range(columns)]
                groups.append(Counter((min(lhs, r), max(lhs, r), lhs * r) for r in rhs))

    matrices = {name: labels[name] for name in ("ArrayA", "ArrayB", "ResultArray")}
    seen = {name: set() for name in matrices}
    registers = [0] * 32
    marker_values, exits = [], []
    counts, sites = Counter(), Counter()
    pending = groups[0].copy()
    groups_done = 0
    pcs, outputs, commits = sha256(), sha256(), sha256()
    with trace.open("rb") as log:
        for line in log:
            commits.update(line)
            match = COMMIT.fullmatch(line)
            require(match is not None, "Malformed Spike commit")
            _, address, encoding, effects = match.groups()
            pc, word = int(address, 16), int(encoding, 16)
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            is_marker = word & RDINSTRET_MASK == RDINSTRET
            if is_marker:
                marker_values.append(writes[(word >> 7) & 31])
            store = STORE.search(effects) if word & 0x7f == 0x23 else None
            if store:
                target, data = (int(field, 16) for field in store.groups())
                if target == labels["tohost"]:
                    exits.append((len(marker_values), data))
            if len(marker_values) == 1 and not is_marker:
                pcs.update(WORD.pack(pc))
                counts["retired"] += 1
                counts["word_loads"] += word & 0x707f == 0x2003
                counts["conditional_branches"] += word & 0x7f == 0x63
                if word & DECODE_MASK == MUL:
                    if groups_done % len(groups) == 0:
                        require(all(len(seen[name]) == words for name in inputs),
                                "MUL precedes a complete input copy")
                    lhs, rhs = registers[(word >> 15) & 31], registers[(word >> 20) & 31]
                    product = (min(lhs, rhs), max(lhs, rhs), writes[(word >> 7) & 31])
                    require(pending[product] > 0, f"Unexpected product at {pc:#x}, group {groups_done}")
                    pending[product] -= 1
                    counts["products"] += 1
                    sites[hex(pc)] += 1
                    if not any(pending.values()):
                        groups_done += 1
                        pending = groups[groups_done % len(groups)].copy()
                if store:
                    for name, base in matrices.items():
                        offset = target - base
                        if not 0 <= offset < 4 * words:
                            continue
                        expected = expected_output if name == "ResultArray" else inputs[name]
                        require(word & 0x707f == 0x2023 and offset not in seen[name]
                                and expected.get(offset) == data, f"Unexpected {name} store at {pc:#x}")
                        seen[name].add(offset)
                        counts[f"{name}_stores"] += 1
                    if len(seen["ResultArray"]) == words:
                        require(groups_done == (counts["matrices"] + 1) * len(groups),
                                "Result matrix completes with missing products")
                        for offset, value in sorted(expected_output.items()):
                            outputs.update(PAIR.pack(offset, value))
                        for offsets in seen.values():
                            offsets.clear()
                        counts["matrices"] += 1
            for reg, value in writes.items():
                if reg:
                    registers[reg] = value
    require(len(marker_values) == 2 and marker_values[1] - marker_values[0] == counts["retired"] + 1,
            "Spike markers disagree with committed instruction count")
    require(exits == [(2, 1)], "Spike benchmark verifier failed")
    require(counts["matrices"] == REPETITIONS and not any(seen.values())
            and counts["products"] == REPETITIONS * size ** 3, "Missing timed products or matrices")
    return {"counts": dict(counts), "timed_mul_sites": dict(sites),
            "matrices_sha256": outputs.hexdigest(), "roi_pcs_sha256": pcs.hexdigest(),
            "spike_commits_sha256": commits.hexdigest()}


def cpu_seconds():
    return sum(usage.ru_utime + usage.ru_stime
               for usage in (getrusage(RUSAGE_SELF), getrusage(RUSAGE_CHILDREN)))


def measure(args):
    start, start_cpu = monotonic(), cpu_seconds()
    require(os.environ.get("SLURM_JOB_ID") == "7241215" and os.sched_getaffinity(0) == {5},
            "Run on CPU5 of allocation 7241215")
    require(not any(args.work.iterdir()), "Use an empty work directory")
    require(file_digest(PROTOCOL) == PROTOCOL_SHA256, "Predeclared protocol differs")
    verify_assembly_tools(args.cross)
    prior = json.loads((RESULTS / "software/matmult-two-column.json").read_bytes())
    require(file_digest(args.spike) == prior["spike_sha256"] and file_digest(args.observer) == OBSERVER,
            "Wrong simulator identity")
    source = args.embench / "src/matmult-int/matmult-int.c"
    require(file_digest(source) == SOURCE, "Wrong Embench source")
    stock = source.read_text()
    anchor = "static int __attribute__ ((noinline))\nbenchmark_body"
    call = "      Test (ArrayA, ArrayB, ResultArray);"
    require(stock.count(anchor) == stock.count(call) == 1, "Wrong benchmark body")

    rows = {}
    for columns, kernel in ((2, KERNEL), (4, FOUR_COLUMNS)):
        row_start, row_cpu = monotonic(), cpu_seconds()
        work = args.work / f"columns-{columns}"
        src = stock.replace(anchor, kernel + anchor).replace(
            call, "      multiply_benchmark (ArrayA, ArrayB, ResultArray);")
        elf, labels, flat = compile_program(src, args, work)
        pcs = work / "pico.pcs"
        observed = json.loads(run(args.observer, work / "pico.bin",
                                  *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                                  "100000000", pcs))
        row = {"stock_cpu": observed, "stock_flat_sha256": sha256(flat).hexdigest(),
               "stock_roi_pcs_sha256": file_digest(pcs)}
        require(observed["error"] is None and observed["exit_word"] == 1, "Pico benchmark verifier failed")
        if columns == 2:
            baseline = prior["rows"]["blocked"]
            require(all(baseline[key] == value for key, value in row.items()),
                    "Two-column replay differs from committed baseline")
        trace = work / "spike.log"
        run_spike(args.spike, elf, trace)
        audited = audit(trace, labels, columns)
        require(audited["roi_pcs_sha256"] == row["stock_roi_pcs_sha256"]
                and audited["counts"]["retired"] + 1 == observed["instret"],
                "Pico and Spike retirements disagree")
        require(audited["matrices_sha256"] == prior["rows"]["blocked"]["spike"]["matrices_sha256"],
                "Output matrix stream differs from committed baseline")
        rows[str(columns)] = {**row, "source_sha256": sha256(src.encode()).hexdigest(),
                             "flat_bytes": len(flat), "spike_elf_sha256": file_digest(elf), "spike": audited,
                             "elapsed_seconds": monotonic() - row_start, "cpu_seconds": cpu_seconds() - row_cpu}

    two, four = (rows[columns]["stock_cpu"]["window_cycles"] for columns in ("2", "4"))
    return {"protocol_sha256": PROTOCOL_SHA256, "runner_sha256": file_digest(Path(__file__)),
            "allocation_id": os.environ["SLURM_JOB_ID"], "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "flags": FLAGS, "configuration": prior["configuration"], "observer_sha256": OBSERVER,
            "spike_sha256": prior["spike_sha256"], "hardware_builds": 0, "added_lut4": 0, "rows": rows,
            "window_cycles_saved": two - four, "window_cycle_reduction_percent": (two - four) / two * 100,
            "speedup": two / four, "selected_columns": 4 if four < two else 2,
            "elapsed_seconds": monotonic() - start, "cpu_seconds": cpu_seconds() - start_cpu}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "cross", "embench", "observer", "spike"):
        parser.add_argument("--" + key, required=True, type=lambda value: Path(value).resolve())
    print(json.dumps(measure(parser.parse_args()), indent=2, allow_nan=False))
