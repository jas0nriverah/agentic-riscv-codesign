"""Measure a stock RV32IM low-halfword mask in the pinned WikiSort soft-float member."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil

from cubic_source_rewrite import (
    APP_FLAGS, ARCH, COMMIT, GCC_REV, REGISTER_VALUE, ROOT, SOFT_FLAGS, SOURCES, digest, require, run, symbols,
)

SOURCE_HASH = "c4dc41cf29895b57ef0dc520acc90fdf9dc4fbd5a4092e1990715f5c49af5f18"
# One-based GCC assembly coordinates in the verified member. Between a site's two
# shifts the shifted register is untouched. Moving AND to its first shift keeps
# the original source value even when that source is reassigned before the root.
PAIRS = ((68, 71), (69, 72), (84, 87), (85, 89), (103, 104), (110, 111), (124, 126), (141, 142))
PRIOR = ROOT / "results/cpu-node-pace/software/wikisort-after-software.json"
CUBIC = ROOT / "results/cpu-node-pace/cubic/source-execution.json"


DIV_ASSEMBLY = "c6133a4208eb61ed81b4d6cabe8437e571d8f9ffc293266fd44fa1340e93d327"
DIV_SOURCE = "6211d333fb874a61e1061545dc9ea798ef5ebb99895d8e8b6e4b2ff894c62bf0"
DIV_OBJECT = "53ef608eed70c8b9208427cd6e545344f5943ebb3702271a33e3c592da4ce7f8"
DIV_PAIRS = ((298, 299), (315, 316), (330, 332), (331, 333), (349, 351), (411, 412), (426, 427), (442, 443))


def verify_mask_lifetime(lines, entry, pairs, spill="60(sp)"):
    """Walk the pinned compiler CFG, including the division dispatch table."""
    labels, code = {}, []
    dispatch = set()
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if line.endswith(":"):
            labels[line[:-1]] = len(code)
        elif line.startswith(".word"):
            target, base = line.split()[1].split("-")
            require(base == ".L20", "Unknown jump table")
            dispatch.add(target)
        elif line and not line.startswith("."):
            op, args = line.split()
            code.append((number, op, args))
    target_lines = {first for first, last in pairs}
    reached = set()
    visited = set()
    pending = [(0, False, "return_address")]
    while pending:
        index, saved, ra = state = pending.pop()
        if state in visited:
            continue
        visited.add(state)
        line, op, args = code[index]
        if index == labels[entry]:
            require(saved, "Mask initialized before saving the return address")
            ra = "mask"
        if line in target_lines:
            require(ra == "mask", f"Mask unavailable at source line {line}")
            reached.add(line)
        if op == "sw" and args == "ra," + spill:
            require(ra == "return_address", "Original return address lost")
            saved = True
        elif op == "lw" and args == "ra," + spill:
            require(saved, "Reload from uninitialized return slot")
            ra = "return_address"
        elif op == "call":
            ra = "clobbered"
        elif op == "jr" and args == "ra":
            require(ra == "return_address", "Return address not restored")
            continue
        else:
            require("ra" not in args.split(",") and spill not in args.split(","),
                    "Unexpected return-register or spill-slot access")
        if op == "jr":
            require(args == "a2" and len(dispatch) == 6, "Unexpected indirect jump")
            successors = [labels[t] for t in dispatch]
        elif op == "j":
            successors = [labels[args]]
        elif op.startswith("b"):
            successors = [index + 1, labels[args.split(",")[-1]]]
        else:
            successors = [index + 1]
        pending.extend((succ, saved, ra) for succ in successors)
    require(reached == target_lines, "Unreachable expected mask site")


def transform(source, mode, *, division=False):
    pairs = DIV_PAIRS if division else PAIRS
    entry, label = (279, ".L18:") if division else (66, ".L99:")
    require(digest(source) == (DIV_ASSEMBLY if division else SOURCE_HASH), "Unexpected soft-float assembly")
    lines = source.read_text().splitlines(keepends=True)
    verify_mask_lifetime(lines, label[:-1], pairs)
    for index, (first, last) in enumerate(pairs):
        op, args = lines[first - 1].split()
        dest, src, amount = args.split(",")
        require(op == "slli" and amount == "16" and lines[last - 1].split() ==
                ["srli", f"{dest},{dest},16"], "Shift pair changed")
        if mode == "masked":
            lines[first - 1] = f"ws_low16_{index}:\n\tand\t{dest},{src},ra\n"
            lines[last - 1] = "\n"
        else:
            lines[last - 1] = f"ws_low16_{index}:\n" + lines[last - 1]
    require(lines[entry].strip() == label, "Hot-path entry moved")
    lines[entry] += "ws_mask_entry:\n"
    if mode == "masked":
        # Each pinned member saves ra before this hot region, makes no calls
        # while the mask is needed, and restores ra before returning.
        lines[entry] += "\tli\tra,65535\n"
    return "".join(lines)


def observed_values(log, names, mode, prefix="ws_"):
    pcs = {names[f"{prefix}low16_{i}"]: i for i in range(len(PAIRS))}
    values = [sha256() for _ in PAIRS]
    counts, registers = Counter(), {0: 0}
    entries, markers, retired = 0, [], 0
    with log.open() as stream:
        for line in stream:
            match = COMMIT.match(line)
            if not match:
                require(not line.startswith("core"), "Unrecognized Spike commit")
                continue
            pc_text, instruction, effects = match.groups()
            word, pc = int(instruction, 16), int(pc_text, 16)
            writes = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(effects)}
            if word & 0xfffff07f == 0xc0202073:
                markers.append(writes[(word >> 7) & 31])
            elif len(markers) == 1:
                retired += 1
                entries += pc == names[prefix + "mask_entry"]
                if pc in pcs:
                    rd, rs = (word >> 7) & 31, (word >> 15) & 31
                    if mode == "masked":
                        require(word & 0xfff0707f == 0x00107033 and registers[1] == 65535 and
                                writes[rd] == registers[rs] & 65535, "Incorrect AND or source value")
                    else:
                        require(word & 0xfff0707f == 0x01005013, "Unexpected stock shift")
                    counts[pcs[pc]] += 1
                    values[pcs[pc]].update(writes[rd].to_bytes(4, "little"))
            registers.update((reg, value) for reg, value in writes.items() if reg)
    require(len(markers) == 2 and markers[1] - markers[0] == retired + 1, "Unreconciled Spike ROI")
    return dict(entries=entries, instret=retired + 1, sites=[
        dict(pc=hex(pc), executions=counts[index], values_sha256=values[index].hexdigest())
        for pc, index in pcs.items()])


def pinned_library(args):
    cubic = json.loads(CUBIC.read_text())
    gcc = args.prefix
    require(digest(Path(gcc + "gcc")) == cubic["gcc_binary_sha256"], "Unexpected GCC")
    require(digest(args.simulator) == json.loads((CUBIC.parent / "cubic-stock-and-sites.json").read_text())
            ["simulator_sha256"], "Unexpected stock simulator")
    require(digest(args.spike) == cubic["execution"]["spike_sha256"], "Unexpected Spike executable")
    library = Path(run(gcc + "gcc", *ARCH, "-print-libgcc-file-name", capture_output=True, text=True).stdout.strip())
    member = run(gcc + "ar", "p", library, "muldf3.o", capture_output=True).stdout
    require(sha256(member).hexdigest() == cubic["packaged_member_sha256"], "Unexpected library member")
    return cubic, library


def rebuild_division(args, cubic, library):
    gcc = args.prefix
    require(args.headers is not None, "Supply the pinned soft-float headers")
    require(digest(args.division_source) == DIV_SOURCE, "Unexpected pinned GCC division source")
    for name in SOURCES:
        if not name.endswith(".c"):
            require(digest(args.headers / Path(name).name) == cubic["gcc_source_files_sha256"][name],
                    f"Changed soft-float header {name}")
    div_source = args.work / "divdf3.s"
    run(gcc + "gcc", *SOFT_FLAGS, "-fPIC", "-I", args.headers, "-S", args.division_source, "-o", div_source)
    packaged = args.work / "packaged.o"
    packaged.write_bytes(run(gcc + "ar", "p", library, "divdf3.o", capture_output=True).stdout)
    require(digest(packaged) == DIV_OBJECT, "Unexpected division archive member")
    rebuilt = args.work / "rebuilt.o"
    run(gcc + "gcc", *ARCH, "-c", div_source, "-o", rebuilt)
    for obj in (packaged, rebuilt):
        run(gcc + "objcopy", "-O", "binary", "-j", ".text.__divdf3", obj, obj.with_suffix(".text"))
    require(packaged.with_suffix(".text").read_bytes() == rebuilt.with_suffix(".text").read_bytes(),
            "Recompiled division function differs from the archive")
    provenance = dict(gcc_source_revision=GCC_REV, divdf3_c_sha256=DIV_SOURCE,
                      source_flags=[*SOFT_FLAGS, "-fPIC"], packaged_text_sha256=digest(packaged.with_suffix(".text")),
                      matched_text_bytes=packaged.with_suffix(".text").stat().st_size)
    return div_source, provenance


def link_firmware(gcc, folder, archive, objects, app, target, startup):
    elf, binary = folder / (target + ".elf"), folder / (target + ".bin")
    mapping = folder / (target + ".map")
    run(gcc + "gcc", *APP_FLAGS, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
        "-L", folder, "-Wl,-Map," + str(mapping), ROOT / startup, *app, "-lm", "-o", elf)
    require(all(f"{archive}({obj.name})" in mapping.read_text() for obj in objects), "Archive override failed")
    run(gcc + "objcopy", "-O", "binary", elf, binary)
    names, _ = symbols(elf, gcc)
    return elf, binary, names


def measure(args):
    stock = json.loads(PRIOR.read_text())["modes"]["software_only"]
    cubic, library = pinned_library(args)
    gcc = args.prefix
    division = args.division_source is not None
    provenance = {}
    expected_count = 800
    active_member = "muldf3"
    if division:
        div_source, provenance = rebuild_division(args, cubic, library)
        previous = json.loads((PRIOR.parent / "wikisort-mask.json").read_text())["measurements"]["masked"]
        stock = dict(binary_sha256=previous["cpu_binary_sha256"], counters=previous["cpu"])
        expected_count = 1200
        active_member = "divdf3"
    app = [args.application / (stem + ".s") for stem in ("embench-hooks", "main", "beebsc", "libwikisort")]
    results = {}
    for mode in ("marked", "masked"):
        folder = args.work / mode
        folder.mkdir()
        source = folder / "muldf3.s"
        mul_assembly = transform(args.member, "masked" if division else mode)
        source.write_text(mul_assembly.replace("ws_", "ws_mul_") if division else mul_assembly)
        archive = folder / "libgcc.a"
        shutil.copyfile(library, archive)
        run(gcc + "gcc", *ARCH, "-c", source, "-o", folder / "muldf3.o")
        objects = [folder / "muldf3.o"]
        if division:
            div_asm = folder / "divdf3.s"
            div_asm.write_text(transform(div_source, mode, division=True))
            objects.append(folder / "divdf3.o")
            run(gcc + "gcc", *ARCH, "-c", div_asm, "-o", objects[-1])
        run(gcc + "ar", "r", archive, *objects)
        elapsed = None
        for target, startup in (("cpu", "hw/sw/startup.S"), ("spike", "src/spike-setup/startup.S")):
            elf, binary, names = link_firmware(gcc, folder, archive, objects, app, target, startup)
            if target == "cpu":
                if mode == "marked":
                    require(digest(binary) == stock["binary_sha256"], "Marked image differs from prior optimized WikiSort")
                elapsed = json.loads(run(args.simulator, binary, *(hex(names[n]) for n in
                                     ("tohost", "instret_start", "instret_stop")), "20000000", capture_output=True).stdout)
                require(elapsed["error"] is None and elapsed["exit_word"] == 1, "WikiSort CPU output verifier failed")
            else:
                cpu = (folder / "cpu.bin").read_bytes()
                spike = binary.read_bytes()
                require(cpu[:8] == spike[:8] and cpu[12:] == spike[12:] and
                        cpu[8:12].hex() == "13000000" and spike[8:12].hex() == "73905230", "Spike startup mismatch")
                log = folder / "commits.log"
                run(args.spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", "--log=" + str(log), elf, capture_output=True)
                trace = observed_values(log, names, mode)
                if division:
                    mul_trace = observed_values(log, names, "masked", prefix="ws_mul_")
                    for site, old in zip(mul_trace["sites"], previous["sites"], strict=True):
                        require(site["executions"] == old["executions"] and site["values_sha256"] == old["values_sha256"],
                                "Previously verified multiply outputs changed")
                    trace["multiply_sites_rechecked"] = mul_trace["sites"]
                require(trace["instret"] == elapsed["instret"], "CPU and Spike retirement windows differ")
                results[mode] = dict(cpu=elapsed, cpu_binary_sha256=digest(folder / "cpu.bin"),
                                     spike_binary_sha256=digest(binary), **trace)
    before, after = results["marked"], results["masked"]
    require(before["cpu"] == stock["counters"], "Stock counter mismatch")
    for original, revised in zip(before["sites"], after["sites"], strict=True):
        require(original["executions"] == revised["executions"] == expected_count and
                original["values_sha256"] == revised["values_sha256"], "Changed per-site results")
    require(before["entries"] == after["entries"] and before["instret"] - after["instret"] ==
            len(PAIRS) * expected_count - 2 * after["entries"], "Mask initialization overhead mismatch")
    return dict(program="wikisort", member="__" + active_member,
                baseline="verified stack-pair deletion and multiply mask" if division else "verified stack-pair deletion",
                member_source_sha256=DIV_ASSEMBLY if division else SOURCE_HASH,
                packaged_object_sha256=DIV_OBJECT if division else cubic["packaged_member_sha256"], **provenance,
                tool_sha256={"gcc": cubic["gcc_binary_sha256"], "stock_simulator": digest(args.simulator),
                             "spike": digest(args.spike)}, measurements=results,
                cycles_saved=before["cpu"]["window_cycles"] - after["cpu"]["window_cycles"],
                stock_clock_speedup=before["cpu"]["window_cycles"] / after["cpu"]["window_cycles"],
                added_lut4=0, new_hardware_builds=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--division-source", type=Path)
    parser.add_argument("--headers", type=Path)
    for arg in ("application", "member", "simulator", "spike", "work"):
        parser.add_argument("--" + arg, type=Path, required=True)
    print(json.dumps(measure(parser.parse_args()), indent=2))
