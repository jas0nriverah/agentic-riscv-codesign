"""Rebuild and exercise Cubic's libgcc shift sites using compiler assembly and Spike."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "hw/engine")]
from hw.engine.placeability import symbols
from hw.engine.rewrite import rewrite, write
from src.tracing import COMMIT, REGISTER_VALUE

RESULT = ROOT / "results/cpu-node-pace/cubic"
FORMULA = "srli(slli(in0,16),16)"
ADD_FORMULA = "add(in0,srli(slli(in1,16),16))"
FUNCTION = "__muldf3"
ARCH = ["-march=rv32im", "-mabi=ilp32"]
SOFT_FLAGS = [*ARCH, "-O2", "-ffunction-sections", "-fdata-sections", "-fvisibility=hidden"]
APP_FLAGS = [*ARCH, "-O2", "-std=gnu17", "-DCPU_MHZ=1", "-DWARMUP_HEAT=1"]
SOFT = ["muldf3.c", "soft-fp.h", "double.h", "op-1.h", "op-2.h", "op-4.h", "op-8.h", "op-common.h"]
SOURCES = [*(f"libgcc/soft-fp/{f}" for f in SOFT), "include/longlong.h", "libgcc/config/riscv/sfp-machine.h"]
GCC_REV = "5115c7e447fc07457443df874bf57840e8316d5f"
SOURCE_SHA = "983e2b42dc7c12597b858bf9a557a86125519e6d288fbc6b98e39d97c70b331d"
MASK, MATCH = 0xfff0707f, 0x0400000b


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    result = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            result.update(chunk)
    return result.hexdigest()


def run(*args, **kwargs):
    return subprocess.run(args, check=True, timeout=120, **kwargs)


def add_sites(stock, original, sites, old):
    from cubic_library_opportunity import stock_counts

    finder_path = RESULT / "cubic-local-candidates.json"
    (candidate,) = (row for row in json.loads(finder_path.read_text()) if row["formula"] == ADD_FORMULA)
    counts = stock_counts(stock)
    expected = {}
    for row in candidate["occurrences"]:
        if row["symbols"] != [FUNCTION]:
            continue
        pcs = tuple(int(pc, 16) for pc in row["pcs"])
        n = row["blockRuns"]
        require(len(pcs) == row["size"] == 3 and n > 0 and row["selectedForSavings"]
                and all(counts[pc] == n for pc in (*pcs, int(row["blockStart"], 16))) and pcs not in expected,
                "Finder site does not match the authenticated stock execution")
        expected[pcs] = n
    baseline = {tuple(s["labels"]): s for s in original}
    require(len(baseline) == len(original) == len(sites), "Rewrite changed the set of static matches")
    outcomes, seen = [], set()
    for site in sites:
        prior = baseline.pop(tuple(site["labels"]))
        require(prior["lines"] == site["lines"] and prior["root_line"] == site["root_line"], "Changed source site")
        pcs = tuple(old[label] for label in site["labels"])
        n = expected.get(pcs)
        require(pcs not in seen, "Repeated marked PC tuple")
        seen.add(pcs)
        member_counts = [counts[pc] for pc in pcs]
        if n is None:
            require(site["status"] == "skipped" or not any(member_counts),
                    "An emitted site lacks a finder record and has executed members")
            n = 0
        outcomes.append(dict(site_id=site["id"], marked_member_pcs=list(map(hex, pcs)),
                             stock_executions_per_member=member_counts, finder_occurrence=pcs in expected,
                             expected_stock_executions=n, before_status=prior["status"], before_reasons=prior["reasons"],
                             after_status=site["status"], after_reasons=site["reasons"],
                             placement=site.get("placed_at")))
    require(not baseline and expected.keys() <= seen, "Unresolved finder site")
    return outcomes, digest(finder_path)


def build(work, toolchain, gcc_source, embench, *, retained_add_low16=False):
    stock = json.loads((RESULT / "cubic-stock-and-sites.json").read_text())
    identity = json.loads((RESULT / "library-object-identity.json").read_text())
    gcc = str(toolchain / "bin/riscv-none-elf-")
    source = work / "source"
    source.mkdir()
    hashes = {}
    for name in SOURCES:
        shutil.copyfile(gcc_source / name, source / Path(name).name)
        hashes[name] = digest(source / Path(name).name)
    require(sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest() == SOURCE_SHA,
            "GCC soft-float source inputs differ from the pinned versions")
    library = Path(run(gcc + "gcc", *ARCH, "-print-libgcc-file-name", capture_output=True, text=True).stdout.strip())
    require(library.is_absolute() and library.is_file(), "Cross compiler cannot resolve libgcc; use a clean compiler environment")
    member = run(gcc + "ar", "p", library, "muldf3.o", capture_output=True).stdout
    require(sha256(member).hexdigest() == identity["object_sha256"], "Unexpected packaged libgcc member")
    for name, expected in stock["sources"].items():
        path = embench / name.removeprefix("benchmarks/embench/") if name.startswith("benchmarks/embench/") else ROOT / name
        require(digest(path) == expected, f"Unexpected benchmark dependency {name}")
    asm = str(work / "muldf3.s")
    run(gcc + "gcc", *SOFT_FLAGS, "-S", "muldf3.c", "-o", asm, cwd=source)
    formula, size = (ADD_FORMULA, 3) if retained_add_low16 else (FORMULA, 2)
    plan = {"slots": [{"slot": 0, "funct3": 0, "formula": formula, "size": size}]}
    if retained_add_low16:
        original, _, _ = rewrite([asm], plan, str(work), gcc, ARCH)
        sites, edits, _ = rewrite([asm], plan, str(work), gcc, ARCH, retained_input_root=True)
    else:
        sites, edits, _ = rewrite([asm], plan, str(work), gcc, ARCH)
    write(asm, str(work), edits)
    require(all(s["function"] == FUNCTION and (retained_add_low16 or s["status"] == "fused") for s in sites),
            "Unexpected library site")
    objcopy = gcc + "objcopy"
    packaged = work / "original.o"
    packaged.write_bytes(member)
    for obj, text in ((packaged, "original.text"), (work / "muldf3.s.o", "rebuilt.text")):
        run(objcopy, "-O", "binary", "-j", ".text.__muldf3", obj, work / text)
    text_sha = digest(work / "original.text")
    require(text_sha == digest(work / "rebuilt.text"), "Compiled function text differs from stock")

    assembly = (work / "muldf3.fused.s").read_text().splitlines(keepends=True)
    # Add symbols at actual emitted instructions without changing any assembler instruction.
    ordered = sorted((s for s in sites if s["status"] == "fused"), key=lambda s: s["placed_line"])
    indices = [i for i, line in enumerate(assembly) if line.strip().startswith(".insn ")]
    for i, site in zip(indices, ordered, strict=True):
        require(assembly[i].strip().split("#")[0].rstrip() == site["fused"], "Unexpected emitted operands")
        assembly[i] = f"cubic_{site['id']}:\n" + assembly[i]
    (work / "muldf3.fused.s").write_text("".join(assembly))
    inputs = [ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c", embench / "support/beebsc.c",
              embench / "src/cubic/basicmath_small.c", embench / "src/cubic/libcubic.c"]

    def link(variant, target, startup):
        libdir = work / variant
        out = work / f"{variant}-{target}"
        run(gcc + "gcc", *APP_FLAGS, "-I", embench / "support", "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            "-L", libdir, "-Wl,-Map," + str(out.with_suffix(".map")), ROOT / startup, *inputs, "-lm", "-o", out.with_suffix(".elf"))
        require(str(libdir / "libgcc.a") + "(muldf3.o)" in out.with_suffix(".map").read_text(), "Stock archive override missing")
        run(objcopy, "-O", "binary", out.with_suffix(".elf"), out.with_suffix(".bin"))
        return out.with_suffix(".elf"), out.with_suffix(".bin")

    variants = {}
    for variant in ("marked", "fused"):
        libdir = work / variant
        libdir.mkdir()
        archive = libdir / "libgcc.a"
        shutil.copyfile(library, archive)
        run(gcc + "gcc", *ARCH, "-c", work / f"muldf3.{variant}.s", "-o", libdir / "muldf3.o")
        run(gcc + "ar", "r", archive, libdir / "muldf3.o")
        variants[variant] = link(variant, "spike", "src/spike-setup/startup.S")
    _, stock_bin = link("marked", "picorv32", "hw/sw/startup.S")
    require(digest(stock_bin) == stock["stock_image_sha256"], "Recovered marked library changed stock Cubic image")
    hw_bytes, spike_bytes = stock_bin.read_bytes(), variants["marked"][1].read_bytes()
    require(len(hw_bytes) == len(spike_bytes) and [i for i, (a, b) in enumerate(zip(hw_bytes, spike_bytes)) if a != b] == [8, 9, 10, 11]
            and hw_bytes[8:12] == bytes.fromhex("13000000") and spike_bytes[8:12] == bytes.fromhex("73905230"),
            "Spike startup differs beyond expected mtvec setup")
    old, _ = symbols(variants["marked"][0], gcc)
    new, _ = symbols(variants["fused"][0], gcc)
    extra = {}
    if retained_add_low16:
        outcomes, finder_digest = add_sites(stock, original, sites, old)
        expected = {tuple(int(pc, 16) for pc in row["marked_member_pcs"]): row["expected_stock_executions"]
                    for row in outcomes if row["after_status"] == "fused"}
        extra = dict(formula=formula, size=size, retained_input_root=True, finder_sha256=finder_digest,
                     function=FUNCTION, site_outcomes=outcomes, expected_total_custom_executions=sum(expected.values()))
    else:
        expected = {tuple(int(pc, 16) for pc in s["pcs"]): s["stock_executions"] for s in identity["sites"]}
    recovered = []
    for s in ordered:
        pcs = tuple(old[label] for label in s["labels"])
        recovered.append({"marked_member_pcs": list(map(hex, pcs)), "fused_pc": hex(new["cubic_" + s["id"]]),
                          "expected_stock_executions": expected.pop(pcs), "encoding_assembly": s["fused"]})
    require(not expected, "Missing archived library sites")
    return {"gcc_source_revision": GCC_REV, "gcc_source_files_sha256": hashes, "gcc_binary_sha256": digest(Path(gcc + "gcc")),
            "packaged_member_sha256": identity["object_sha256"], "matched_function_text_sha256": text_sha,
            "matched_function_bytes": (work / "original.text").stat().st_size, "marked_hardware_flat_sha256": digest(stock_bin),
            "spike_flat_sha256": {name: digest(paths[1]) for name, paths in variants.items()}, "sites": recovered, **extra}


def exercise(work, spike, extension, result, *, retained_add_low16=False):
    trace = work / "custom.log"
    params = [spike, "--isa=rv32im_zicntr", "-m16"]
    extension_name = "cubic_add_low16" if retained_add_low16 else "cubic_low16"
    mask = 0xfe00707f if retained_add_low16 else MASK
    run(*params, work / "marked-spike.elf", capture_output=True)
    run(*params, "--extlib=" + str(extension), "--extension=" + extension_name, "--log-commits", "--log=" + str(trace),
        work / "fused-spike.elf", capture_output=True)
    expected = {int(row["fused_pc"], 16) for row in result["sites"]}
    counts = Counter()
    markers, registers = [], {0: 0}
    retired = 0
    with trace.open() as stream:
        for line in stream:
            match = COMMIT.match(line)
            if not match:
                require(not line.startswith("core"), "Unrecognized commit")
                continue
            address, raw, effects = match.groups()
            word = int(raw, 16)
            writes = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(effects)}
            if word & 0xfffff07f == 0xc0202073:
                markers.append(writes[(word >> 7) & 31])
            elif len(markers) == 1:
                retired += 1
                if word & 0x7f == 0x0b:
                    pc, rd, rs1 = int(address, 16), (word >> 7) & 31, (word >> 15) & 31
                    require(pc in expected and word & mask == MATCH, "Unexpected ROI custom instruction")
                    if retained_add_low16:
                        rs2 = (word >> 20) & 31
                        value = (registers[rs1] + (registers[rs2] & 0xffff)) & 0xffffffff
                    else:
                        value = registers[rs1] & 0xffff
                    require(writes.get(rd) == value, "Incorrect logged custom result")
                    counts[pc] += 1
            registers.update((reg, value) for reg, value in writes.items() if reg)
    require(len(markers) == 2 and markers[1] - markers[0] == retired + 1, "Unreconciled ROI trace")
    for row in result["sites"]:
        row["observed_fused_executions"] = counts[int(row["fused_pc"], 16)]
        require(row["observed_fused_executions"] == row["expected_stock_executions"], "Site count differs")
    stock = json.loads((RESULT / "cubic-stock-and-sites.json").read_text())["stock"]
    executed = sum(counts.values())
    reduction = (result.get("size", 2) - 1) * executed
    require(stock["instret"] - 1 - retired == reduction, "Retirement reduction differs from replacements")
    if retained_add_low16:
        require(result["expected_total_custom_executions"] == executed, "Wrong total custom executions")
    configuration = "add_with_low16" if retained_add_low16 else "low16"
    source = Path(__file__).with_name(extension_name + "_spike.cc")
    return {"spike_sha256": digest(spike), "extension_sha256": digest(extension), "commit_log_sha256": digest(trace),
            "extension_source_sha256": digest(source),
            "marked_exit_status": 0, "fused_exit_status": 0, "fused_roi_markers": markers, "fused_roi_instructions": retired,
            "stock_roi_instructions": stock["instret"] - 1, "retired_reduction": reduction,
            "custom_writes_checked_in_roi": executed, "configuration": f"RV32IM_Zicntr Spike, singleton {configuration} functional extension",
            "new_fpga_builds": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("gcc-source", "embench", "toolchain", "work", "spike", "extension"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--retained-add-low16", action="store_true", help="Verify retained-input placement of add with low16")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir()
    retained = args.retained_add_low16
    receipt = build(work, args.toolchain.resolve(), args.gcc_source.resolve(), args.embench.resolve(), retained_add_low16=retained)
    receipt["execution"] = exercise(work, args.spike.resolve(), args.extension.resolve(), receipt, retained_add_low16=retained)
    print(json.dumps(receipt, indent=2))
