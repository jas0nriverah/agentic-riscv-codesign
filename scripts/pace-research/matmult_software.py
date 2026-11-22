"""Measure two-column blocking on stock PicoRV32 and check every timed product in Spike."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import Struct

from aha_bound_firmware import FLAGS, ROOT, require, run, symbols, verify_assembly_tools
from edn_fir_trace import RDINSTRET, RDINSTRET_MASK, STORE
from edn_narrow_execution import COMMIT, CUSTOM, DECODE_MASK, MUL, REG, file_digest, run_spike
from hw.engine.cycle_cost import instruction_cycles
from hw.isaforge.features import parse_formula

SOURCE = "d070416c56a5fe1c66ae8f16ca10f59e7c0002a6dbd62ff1db633914220f959d"
OBSERVER = "cd91d61546243b04bdfa7da438b12d753e2878668080bdeca8129a727d59e3df"
RESULTS = ROOT / "results/cpu-node-pace"
MATRIX_SIZE, REPETITIONS = 20, 46
WORD = Struct("<I")
PAIR = Struct("<II")
KERNEL = """/* The benchmark owns three separate buffers. Keep both dot products in
   registers while sharing the load from A. */
static void __attribute__ ((noinline, noclone))
multiply_benchmark (const matrix A, const matrix B, long (*restrict Res)[UPPERLIMIT])
{
  for (int row = 0; row < UPPERLIMIT; row++)
    for (int col = 0; col < UPPERLIMIT; col += 2)
      {
        long first = 0, second = 0;
        for (int index = 0; index < UPPERLIMIT; index++)
          {
            long a = A[row][index];
            first += a * B[index][col];
            second += a * B[index][col + 1];
          }
        Res[row][col] = first;
        Res[row][col + 1] = second;
      }
}

"""


def compile_program(src, args, work):
    cc = str(args.cross / "riscv-none-elf-")
    work.mkdir()
    path = work / "matmult-int.c"
    path.write_text(src)
    sources = (ROOT / "benchmarks/embench-hooks.c", args.embench / "support/main.c",
               args.embench / "support/beebsc.c", path)
    flags = [*FLAGS, "-I", args.embench / "support"]
    assembly = []
    for source in sources:
        asm = work / (source.stem + ".s")
        run(cc + "gcc", *flags, "-S", source, "-o", asm)
        assembly.append(asm)
    elf = work / "spike.elf"
    for flavor, start in (("pico", ROOT / "hw/sw/startup.S"), ("spike", ROOT / "src/spike-setup/startup.S")):
        obj = work / (flavor + "-startup.o")
        run(cc + "gcc", *flags, "-c", start, "-o", obj)
        run(cc + "gcc", *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            obj, *assembly, "-lm", "-o", work / (flavor + ".elf"))
        run(cc + "objcopy", "-O", "binary", work / (flavor + ".elf"), work / (flavor + ".bin"))
    labels, _ = symbols(elf, cc)
    pico, spike = ((work / (target + ".bin")).read_bytes() for target in ("pico", "spike"))
    require(pico[8:12] == bytes.fromhex("13000000") and spike[8:12] == bytes.fromhex("73905230")
            and pico[:8] + pico[12:] == spike[:8] + spike[12:], "Firmware differs beyond startup mtvec")
    return elf, labels, pico


def model(blocked):
    values = []
    seed = 0
    for _ in range(2 * MATRIX_SIZE ** 2):
        seed = (133 * seed + 81) % 8095
        values.append(seed)
    size = MATRIX_SIZE
    a, b = values[:size ** 2], values[size ** 2:]
    products, stores, final = [], {}, {}
    columns = 2 if blocked else 1
    for row in range(size):
        for col in range(0, size, columns):
            sums = [0] * columns
            for index in range(size):
                # The pinned compiler schedules the higher-column MUL before the lower-column MUL.
                for lane in reversed(range(columns)):
                    lhs, rhs = a[row * size + index], b[index * size + col + lane]
                    products.append((min(lhs, rhs), max(lhs, rhs), lhs * rhs))
                    sums[lane] += lhs * rhs
            for lane, value in enumerate(sums):
                final[4 * (row * size + col + lane)] = value
    for name, matrix in (("ArrayA", a), ("ArrayB", b)):
        stores[name] = {4 * i: value for i, value in enumerate(matrix)}
    return products, stores, final


def audit(log, labels, blocked, custom_pcs=()):
    products, expected_copies, expected_output = model(blocked)
    registers = [0] * 32
    markers, exits = [], []
    pc_hash, output_hash = sha256(), sha256()
    matrix_words = MATRIX_SIZE ** 2
    matrices = {name: labels[name] for name in ("ArrayA", "ArrayB", "ResultArray")}
    counts = Counter()
    mul_sites, copies, output = Counter(), {"ArrayA": set(), "ArrayB": set()}, {}
    product_idx = 0
    with log.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            match = COMMIT.fullmatch(line)
            require(match is not None, f"Malformed Spike commit {index}")
            _, address, encoding, effects = match.groups()
            pc, word = int(address, 16), int(encoding, 16)
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            if word & RDINSTRET_MASK == RDINSTRET:
                markers.append((index, writes[(word >> 7) & 31]))
            is_store = word & 0x7f == 0x23
            store = STORE.search(effects) if is_store else None
            if store is not None:
                address, data = (int(field, 16) for field in store.groups())
                if address == labels["tohost"]:
                    exits.append((index, data))
            if len(markers) == 1 and index > markers[0][0]:
                pc_hash.update(WORD.pack(pc))
                counts["retired"] += 1
                form = word & DECODE_MASK
                if form in (MUL, CUSTOM):
                    require((form == CUSTOM) == (pc in custom_pcs), f"Unexpected multiply form at {pc:#x}")
                    lhs, rhs = registers[(word >> 15) & 31], registers[(word >> 20) & 31]
                    result = writes[(word >> 7) & 31]
                    require((min(lhs, rhs), max(lhs, rhs), result) == products[product_idx % len(products)],
                            f"MUL operands or result disagree with reference at commit {index}")
                    mul_sites[hex(pc)] += 1
                    counts["MUL"] += 1
                    product_idx += 1
                counts["ADDI"] += word & 0x707f == 0x13
                counts["ADD"] += word & 0xfe00707f == 0x33
                counts["LW"] += word & 0x707f == 0x2003
                counts["branches"] += word & 0x7f == 0x63
                if store is not None:
                    counts["stores"] += 1
                    for name, base in matrices.items():
                        offset = address - base
                        if not 0 <= offset < 4 * matrix_words:
                            continue
                        require(word & 0x707f == 0x2023, f"Unexpected store width at {pc:#x}")
                        counts[name + "_stores"] += 1
                        if name == "ResultArray":
                            output[offset] = data
                            if offset == 4 * (matrix_words - 1) and product_idx == (counts["matrices"] + 1) * len(products):
                                require(output == expected_output and all(len(s) == matrix_words for s in copies.values()),
                                        f"Matrix iteration {counts['matrices']} differs")
                                for target, value in sorted(output.items()):
                                    output_hash.update(PAIR.pack(target, value))
                                output.clear()
                                for written in copies.values():
                                    written.clear()
                                counts["matrices"] += 1
                        else:
                            require(offset not in copies[name] and data == expected_copies[name][offset],
                                    f"Incorrect copy into {name} at commit {index}")
                            copies[name].add(offset)
            for reg, value in writes.items():
                if reg:
                    registers[reg] = value
    require(len(markers) == 2 and markers[1][1] - markers[0][1] == counts["retired"] + 1,
            "Spike retirement markers disagree with trace")
    require(len(exits) == 1 and exits[0][0] > markers[1][0] and exits[0][1] == 1,
            "Spike did not exit through verifier success")
    require(counts["matrices"] == REPETITIONS and not output and not any(copies.values())
            and product_idx == REPETITIONS * len(products), "Missing timed operations")
    return {"roi_pcs_sha256": pc_hash.hexdigest(), "matrices_sha256": output_hash.hexdigest(),
            "counts": dict(counts), "timed_mul_sites": dict(mul_sites),
            "timed_operand_min": min(lhs for lhs, _, _ in products),
            "timed_operand_max": max(rhs for _, rhs, _ in products),
            "timed_product_max": max(product for _, _, product in products),
            "output_max": max(expected_output.values())}


def measure(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Pin one CPU and use an empty work directory")
    verify_assembly_tools(args.cross)
    pinned_spike = json.loads((RESULTS / "software/edn-narrow-execution.json").read_bytes())["provenance"]["spike_sha256"]
    require(file_digest(args.spike) == pinned_spike and file_digest(args.observer) == OBSERVER, "Wrong simulator identity")
    source = args.embench / "src/matmult-int/matmult-int.c"
    require(file_digest(source) == SOURCE, "Wrong Embench input")
    stock = source.read_text()
    anchor = "static int __attribute__ ((noinline))\nbenchmark_body"
    call = "      Test (ArrayA, ArrayB, ResultArray);"
    require(stock.count(anchor) == stock.count(call) == 1, "Wrong benchmark body")
    blocked = stock.replace(anchor, KERNEL + anchor).replace(call, "      multiply_benchmark (ArrayA, ArrayB, ResultArray);")
    prior = json.loads((RESULTS / "early-capture/transfer/matmult-int.json").read_bytes())
    rows = {}
    for name, src in (("stock", stock), ("blocked", blocked)):
        work = args.work / name
        elf, labels, flat = compile_program(src, args, work)
        pcs = work / "pico.pcs"
        observed = json.loads(run(args.observer, work / "pico.bin",
                                  *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                                  "100000000", pcs))
        raw = {"stock_cpu": observed, "stock_flat_sha256": sha256(flat).hexdigest(),
               "stock_roi_pcs_sha256": file_digest(pcs)}
        require(observed["error"] is None and observed["exit_word"] == 1, f"Pico verification failed in {name}")
        if name == "stock":
            require(all(prior[k] == v for k, v in raw.items()), "Rebuilt control differs from retained stock run")
        trace = work / "spike.log"
        run_spike(args.spike, elf, trace)
        audited = audit(trace, labels, name == "blocked")
        require(audited["roi_pcs_sha256"] == raw["stock_roi_pcs_sha256"]
                and audited["counts"]["retired"] + 1 == observed["instret"], "Pico and Spike retirements disagree")
        rows[name] = {**raw, "source_sha256": sha256(src.encode()).hexdigest(), "flat_bytes": len(flat),
                      "spike_elf_sha256": file_digest(elf), "spike": audited}
    a, b = (rows[name]["stock_cpu"]["window_cycles"] for name in ("stock", "blocked"))
    require(rows["stock"]["spike"]["matrices_sha256"] == rows["blocked"]["spike"]["matrices_sha256"],
            "Stock and blocked output matrix streams differ")
    replacements = rows["blocked"]["spike"]["counts"]["MUL"]
    stock_cost = instruction_cycles(parse_formula("mul(in0,in1)"))
    edn = json.loads((RESULTS / "narrow-multiply/headroom.json").read_bytes())
    serial_cost = edn["serial"]["service_cycles"]
    saved = replacements * (stock_cost - serial_cost)
    projected = b - saved
    return {"configuration": prior["configuration"], "flags": FLAGS, "observer_sha256": OBSERVER,
            "spike_sha256": pinned_spike, "added_lut4": 0, "hardware_builds": 0, "rows": rows,
            "window_cycles_saved": a - b, "window_cycle_reduction_percent": (a - b) / a * 100,
            "stock_clock_speedup": a / b,
            "serial_projection_on_blocked": {
                "stock_cycles_per_mul": stock_cost, "serial_cycles_per_replacement": serial_cost,
                "replacements": replacements, "projected_cycles_saved": saved, "projected_cycles": projected,
                "projected_stock_clock_speedup_over_blocked": b / projected,
                "clock_ratio_to_tie_blocked": projected / b,
            }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "cross", "embench", "observer", "spike"):
        parser.add_argument("--" + key, required=True, type=lambda v: Path(v).resolve())
    print(json.dumps(measure(parser.parse_args()), indent=2, allow_nan=False))
