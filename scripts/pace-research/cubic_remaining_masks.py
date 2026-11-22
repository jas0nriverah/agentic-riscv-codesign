"""Bound remaining low-halfword hardware coverage and exercise Cubic's __multf3 software alternative."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil

from cubic_mask_transfer import observe
from wikisort_mask import (
    ARCH, CUBIC, GCC_REV, SOFT_FLAGS, digest, link_firmware, pinned_library, rebuild_division,
    require, run, symbols, transform, verify_mask_lifetime,
)

QUAD_PINS = {
    "multf3.c": "844b3e9141e55278efeaef5b9d9570497cc13264a5895e3f1fbee1666eea9008",
    "quad.h": "c6529400e44b7931eb00cbe54e0725da1f22bb06c8e13e0f71adaeb862f8fb40",
}
QUAD_ASM = "f9b18d7a333384f6e5792c2526a54aeda2cff8b523cbd0128629040ea41cbabf"
QUAD_OBJECT = "bfed1282389798bd8dd9cd247242cbd33e86e54580a0f5394bf125a56b0ac0cc"
QUAD_PAIRS = (
    (17, 21), (62, 65), (117, 119), (118, 120), (142, 144), (149, 150), (167, 168), (169, 171),
    (187, 189), (207, 212), (208, 210), (229, 231), (257, 258), (276, 277), (343, 344), (360, 362),
    (377, 378), (401, 404), (462, 464), (480, 483), (498, 500), (519, 520), (561, 562), (596, 597),
)
NAMES = {"muldf3": 8, "divdf3": 8, "multf3": 24}


def quad_source(args, library):
    for name, pin in QUAD_PINS.items():
        require(digest(args.quad / name) == pin, f"Unexpected GCC {name}")
    assembly = args.work / "multf3.s"
    run(args.prefix + "gcc", *SOFT_FLAGS, "-fPIC", "-I",
        args.headers, "-S", args.quad / "multf3.c", "-o", assembly)
    require(digest(assembly) == QUAD_ASM, "Unexpected quadruple multiply assembly")
    packaged = args.work / "multf3.packaged.o"
    packaged.write_bytes(run(args.prefix + "ar", "p", library, "multf3.o", capture_output=True).stdout)
    require(digest(packaged) == QUAD_OBJECT, "Unexpected packaged quadruple multiply")
    rebuilt = args.work / "multf3.rebuilt.o"
    run(args.prefix + "gcc", *ARCH, "-c", assembly, "-o", rebuilt)
    for obj in (packaged, rebuilt):
        run(args.prefix + "objcopy", "-O", "binary", "-j", ".text.__multf3", obj, obj.with_suffix(".text"))
    require(packaged.with_suffix(".text").read_bytes() ==
            rebuilt.with_suffix(".text").read_bytes(), "Changed member text")
    return assembly, dict(source_revision=GCC_REV, sources_sha256=QUAD_PINS, assembly_sha256=QUAD_ASM,
                          package_member_sha256=QUAD_OBJECT, text_sha256=digest(packaged.with_suffix(".text")),
                          text_bytes=packaged.with_suffix(".text").stat().st_size)


def edit_quad(source, edited):
    lines = source.read_text().splitlines(keepends=True)
    require(digest(source) == QUAD_ASM and lines[111].strip() == ".L245:", "Unknown quadruple multiply source")
    verify_mask_lifetime(lines, ".L245", QUAD_PAIRS[2:], spill="172(sp)")
    lines[111] += "multf3_mask_entry:\n"
    if edited:
        lines[111] += "\tli\tra,65535\n"
    for i, (first, last) in enumerate(QUAD_PAIRS):
        op, args = lines[first-1].split()
        dest, src, amount = args.split(",")
        require(op == "slli" and amount == "16" and lines[last-1].split() == ["srli", f"{dest},{dest},16"],
                "Shift pair changed")
        # The newly produced value is dead until the original right shift.
        require(all(not line.strip().endswith(":") and not re.search(r"\b"+dest+r"\b", line)
                    for line in lines[first:last-1]), "Live temporary or alternate entry")
        label = f"multf3_low16_{i}:\n"
        if edited:
            prefix, mask_reg = "", "ra"
            if i < 2:
                require(dest != src, "Local mask would destroy its input")
                prefix, mask_reg = f"\tli\t{dest},65535\n", dest
            lines[first-1] = prefix + label + f"\tand\t{dest},{src},{mask_reg}\n"
            lines[last-1] = "\n"
        else:
            lines[last-1] = label + lines[last-1]
    return "".join(lines)


def residual_inventory(args, new_names, binary, log, *, quad_masked=False):
    prior = json.loads((CUBIC.parent / "cubic-stock-and-sites.json").read_text())
    require(digest(args.application / "pace-stock.bin") ==
            prior["stock_image_sha256"], "Wrong original Cubic binary")
    old_names, _ = symbols(args.application / "pace-stock.elf", args.prefix)
    original, current = (args.application / "pace-stock.bin").read_bytes(), binary.read_bytes()
    records = json.loads((CUBIC.parent / "cubic-local-candidates.json").read_text())
    record, = (row for row in records if row["formula"] == "srli(slli(in0,16),16)")
    rows, watch = [], set()
    for site in record["occurrences"]:
        member, = site["symbols"]
        if member in ("__muldf3", "__divdf3") or (quad_masked and member == "__multf3"):
            continue
        pcs = []
        for pc_text in site["pcs"]:
            old_pc = int(pc_text, 16)
            pc = new_names[member] + old_pc - old_names[member]
            off, new_off = old_pc - 0x80000000, pc - 0x80000000
            word = original[off:off+4]
            require(len(word) == 4 and current[new_off:new_off+4] == word, "Mapped instruction differs")
            pcs.append(pc)
            watch.add(f"0x{pc:08x}".encode())
        rows.append(dict(member=member, original_pcs=site["pcs"], pcs=list(
            map(hex, pcs)), previous=site["blockRuns"]))
    counts = Counter()
    markers = 0
    with log.open("rb") as stream:
        for line in stream:
            if not line.startswith(b"core   0: 3 0x"):
                continue
            if b"(0xc02" in line and int(line.split()[4][3:-1], 16) & 0xfffff07f == 0xc0202073:
                markers += 1
                continue
            if markers == 1:
                pc = line[12:22]
                if pc in watch:
                    counts[pc] += 1
    require(markers == 2, "Retirement markers absent")
    for row in rows:
        first, last = (counts[f"0x{int(p,16):08x}".encode()] for p in row["pcs"])
        require(first == last == row["previous"], "Changed dynamic site or unresolved trace")
        row["executions"] = last
    require(len(rows) == (17 if quad_masked else 41), "Incomplete inventory")
    runs = sum(row["executions"] for row in rows)
    return dict(sites=rows, dynamic_executions=runs, projected_maximum_cycles_saved=11*runs)


def measure(args):
    prior, library = pinned_library(args)
    div, _ = rebuild_division(args, prior, library)
    quad, proof = quad_source(args, library)
    baseline = json.loads((CUBIC.parent / "mask-transfer.json").read_text())["measurements"]["both"]
    app = [args.application / (stem+".s")
           for stem in ("embench-hooks", "main", "beebsc", "basicmath_small", "libcubic")]
    results = {}
    for mode in ("control", "masked"):
        folder = args.work / mode
        folder.mkdir()
        local = folder / "libgcc.a"
        shutil.copyfile(library, local)
        objects = []
        for member, code in (("multf3", edit_quad(quad, mode == "masked")),
                             ("muldf3", transform(args.member, "masked")), ("divdf3", transform(div, "masked", division=True))):
            asm, obj = folder / (member+".s"), folder / (member+".o")
            asm.write_text(code.replace("ws_", member+"_"))
            run(args.prefix+"gcc", *ARCH, "-c", asm, "-o", obj)
            objects.append(obj)
        run(args.prefix+"ar", "r", local, *objects)
        _, binary, names = link_firmware(args.prefix, folder, local, objects, app, "cpu", "hw/sw/startup.S")
        if mode == "control":
            require(digest(binary) == baseline["cpu_binary_sha256"], "Control image drift")
        cpu = json.loads(run(args.simulator, binary, *(hex(names[n]) for n in ("tohost", "instret_start", "instret_stop")),
                             "100000000", capture_output=True).stdout)
        require(cpu["error"] is None and cpu["exit_word"] == 1, "Cubic CPU verifier failed")
        elf, sbinary, snames = link_firmware(args.prefix, folder, local,
                                             objects, app, "spike", "src/spike-setup/startup.S")
        a, b = binary.read_bytes(), sbinary.read_bytes()
        require(a[:8] == b[:8] and a[12:] == b[12:] and a[8:12].hex() == "13000000" and b[8:12].hex() == "73905230",
                "Spike startup mismatch")
        log = folder/"commits.log"
        run(args.spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", "--log="+str(log), elf, capture_output=True)
        masked = {"muldf3", "divdf3"} if mode == "control" else set(NAMES)
        trace = observe(log, snames, masked, member_sizes=NAMES, local_sites={("multf3", 0), ("multf3", 1)})
        require(trace["instret"] == cpu["instret"], "Spike retirement mismatch")
        if mode == "control":
            require(cpu == baseline["cpu"], "Control counters drift")
            inventory = residual_inventory(args, names, binary, log)
            expected = {r["pcs"][-1]: r["executions"] for r in inventory["sites"] if r["member"] == "__multf3"}
            require(expected == {s["pc"]: s["executions"]
                    for s in trace["sites"]["multf3"]}, "Wrong recovered sites")
        else:
            remaining = residual_inventory(args, names, binary, log, quad_masked=True)
        for member in NAMES:
            reference = baseline if member in ("muldf3", "divdf3") else results.get("control")
            if reference:
                for old, new in zip(reference["sites"][member], trace["sites"][member], strict=True):
                    require(old["values_sha256"] == new["values_sha256"] and old["executions"] == new["executions"],
                            "Changed per-site results")
                require(trace["entries"][member] == reference["entries"][member], "Changed hot entries")
        results[mode] = dict(cpu=cpu, cpu_binary_sha256=digest(
            binary), spike_binary_sha256=digest(sbinary), **trace)
    old, new = results["control"], results["masked"]
    runs = [s["executions"] for s in new["sites"]["multf3"]]
    setups = new["entries"]["multf3"] + sum(runs[:2])
    require(old["instret"]-new["instret"] == sum(runs)-2*setups, "Mask setup accounting mismatch")
    return dict(program="cubic", baseline="double multiply and divide masks", member="__multf3", member_identity=proof,
                inventory=inventory, post_edit_inventory=remaining, measurements=results, new_mask_initializations=setups,
                cycles_saved=old["cpu"]["window_cycles"]-new["cpu"]["window_cycles"],
                optimized_speedup=old["cpu"]["window_cycles"]/new["cpu"]["window_cycles"],
                new_hardware_builds=0, added_lut4=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    for arg in ("division-source", "headers", "application", "member", "simulator", "spike", "quad", "work"):
        parser.add_argument("--"+arg, type=Path, required=True)
    print(json.dumps(measure(parser.parse_args()), indent=2))
