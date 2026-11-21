"""Check one WikiSort assembly deletion on the stock PicoRV32 simulator."""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path

from hw.engine.rewrite import rewrite
from isaforge.software_dominance import alternative_at_fused_site

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "hw/engine/results/builds/4ceca1e6e8b1.json"
NATIVE = ROOT / "results/pace-cycle-selection/native/environment.json"
FORMULA = "addi(addi(in0,-16),16)"


def run(*command):
    return subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, text=True,
                          check=True, timeout=30).stdout


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def require_stock_parity(stock_image, roundtrip_image, original, stock, receipt):
    require(stock_image == roundtrip_image, "C-to-assembly stock image differs")
    require(original["error"] is None and original["exit_word"] == 1, "Stock program verification failed")
    require(int(stock["cycles"]) == receipt["baseline_cycles"] == original["window_cycles"]
            and int(stock["instret"]) == receipt["baseline_instret"] == original["instret"],
            "Stock output does not match both archived counters")


def disassembly(objdump, elf):
    rows = []
    for line in run(objdump, "-d", "--disassemble=TestCompare", elf).splitlines():
        match = re.fullmatch(r"([0-9a-f]{8}):\s+([0-9a-f]{8})\s+(.*)", line.strip())
        if match:
            address, word, instruction = match.groups()
            rows.append({"pc": f"0x{address}", "word": word, "instruction": instruction})
    return rows


def measure(cross: Path, embench: Path, simulator: Path, work: Path) -> dict:
    reference = json.loads(NATIVE.read_text())
    receipt = json.loads(RECEIPT.read_text())["programs"]["wikisort"]
    with (ROOT / "hw/results/baseline.csv").open(newline="") as baseline:
        stock = next(row for row in csv.DictReader(baseline) if row["benchmark"] == "wikisort")
    gcc, objcopy, objdump, nm = (cross / f"riscv-none-elf-{tool}"
                               for tool in ("gcc", "objcopy", "objdump", "nm"))
    cc1 = cross.parent / "libexec/gcc/riscv-none-elf/15.2.0/cc1"
    measured_tools = (gcc, cc1, objcopy, objdump, nm)
    tool_hashes = {path.name: digest(path) for path in measured_tools}
    for path in measured_tools:
        pins = [tool["sha256"] for name, tool in reference["tools"].items()
                if name.rsplit("/", 1)[-1] == path.name]
        require(tool_hashes[path.name] in pins, f"Tool hash mismatch for {path.name}")

    sources = ["hw/rtl/picorv32.v", "hw/rtl/core_top.v", "hw/sim/core_sim.cpp", "Makefile"]
    for source in sources:
        require(digest(ROOT / source) == reference["work_hashes"][source], f"Source hash mismatch for {source}")
    startup = ROOT / "hw/sw/startup.S"
    hooks = ROOT / "benchmarks/embench-hooks.c"
    linker = ROOT / "src/spike-setup/memory-layout.ld"
    lib = embench / "src/wikisort/libwikisort.c"
    main = embench / "support/main.c"
    beebsc = embench / "support/beebsc.c"
    flags = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17", "-DCPU_MHZ=1", "-DWARMUP_HEAT=1",
             "-I", str(embench / "support")]
    asm = work / "libwikisort.s"
    edit = work / "libwikisort-edited.s"
    run(gcc, *flags, "-S", lib, "-o", asm)

    def build(source, name):
        elf, binary = work / f"{name}.elf", work / f"{name}.bin"
        run(gcc, *flags, "-nostartfiles", "-T", linker, startup, hooks, main, beebsc, source, "-lm", "-o", elf)
        run(objcopy, "-O", "binary", elf, binary)
        return elf, binary

    def simulate(elf, binary):
        addresses = {name: f"0x{address}" for address, _, name in (line.split() for line in run(nm, elf).splitlines())}
        return json.loads(run(simulator, binary, addresses["tohost"], addresses["instret_start"],
                              addresses["instret_stop"], "20000000"))

    original_elf, original_bin = build(lib, "stock")
    _, roundtrip_bin = build(asm, "roundtrip")
    original = simulate(original_elf, original_bin)
    require_stock_parity(original_bin.read_bytes(), roundtrip_bin.read_bytes(), original, stock, receipt)

    manifest = {"slots": [{"formula": FORMULA, "slot": 0, "size": 2, "funct3": 0}]}
    sites, _, _ = rewrite([str(asm)], manifest, str(work), str(cross / "riscv-none-elf-"), flags)
    matches = [site for site in sites if site["function"] == "TestCompare"]
    require(len(matches) == 1, "Expected one matched TestCompare site")
    site, = matches
    alternative = alternative_at_fused_site(site)
    require(alternative is not None and alternative.source == alternative.destination == "sp",
            "Expected a legal TestCompare self-move")
    historical = next(row for row in receipt["sites"] if row["function"] == "TestCompare")
    before = disassembly(objdump, original_elf)
    require([row["word"] for row in before] == ["ff010113", "00c52533", "01010113", "00008067"]
            and [before[i]["pc"] for i in (0, 2)] == historical["pcs"],
            "TestCompare differs from the archived site")
    lines = asm.read_text().splitlines(keepends=True)
    remove = set(site["lines"])
    require([lines[i - 1].strip() for i in sorted(remove)] == historical["original"],
            "Matched source assembly differs from the archived site")
    edit.write_text("".join(line for i, line in enumerate(lines, 1) if i not in remove))

    edited_elf, edited_bin = build(edit, "edited")
    after = disassembly(objdump, edited_elf)
    require([row["word"] for row in after] == ["00c52533", "00008067"], "Unexpected rewritten TestCompare")
    edited = simulate(edited_elf, edited_bin)
    require(edited["error"] is None and edited["exit_word"] == 1, "Edited program verification failed")
    instret_saved = original["instret"] - edited["instret"]
    require(instret_saved == 2 * historical["runs"], "Edited instruction count does not reconcile with executions")
    return {
        "configuration": "stock PicoRV32 FUSED=0 ENABLE_MUL=1 ENABLE_DIV=1 FAST_MUL=0",
        "tool_sha256": {**tool_hashes, "stock_simulator": digest(simulator)},
        "source_sha256": {**{source: digest(ROOT / source) for source in sources},
                          **{path.name: digest(path) for path in (startup, hooks, linker, lib, main, beebsc)}},
        "flags": flags[:-1] + ["<Embench>/support", "-nostartfiles", "-T", "src/spike-setup/memory-layout.ld"],
        "archive_build": RECEIPT.stem,
        "site": {"function": site["function"], "formula": FORMULA, "deleted_assembly_lines": sorted(remove),
                 "source_and_destination": "sp", "archived_window_executions": historical["runs"],
                 "original_disassembly": before, "edited_disassembly": after},
        "stock_binary_sha256": digest(original_bin),
        "stock_roundtrip_binary_sha256": digest(roundtrip_bin),
        "edited_binary_sha256": digest(edited_bin),
        "stock": original,
        "software_only": edited,
        "instret_saved": instret_saved,
        "cycles_saved": original["window_cycles"] - edited["window_cycles"],
        "cycle_speedup": original["window_cycles"] / edited["window_cycles"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cross-bin", required=True, type=Path)
    parser.add_argument("--embench", required=True, type=Path)
    parser.add_argument("--simulator", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    args.work.mkdir()
    print(json.dumps(measure(args.cross_bin.resolve(), args.embench.resolve(), args.simulator.resolve(),
                             args.work.resolve()), indent=2))


if __name__ == "__main__":
    main()
