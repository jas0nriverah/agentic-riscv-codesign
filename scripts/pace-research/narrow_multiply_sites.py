"""Prove operand width at EDN RV32 low-word MUL sites in archived firmware."""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import json
import lzma
import os

from constant_operand_sites import BRANCHES, MASK, RET, _decode, discover, from_flat, signed
from constant_operand_transfer import INPUTS, ROOT, SOFTWARE, audit, check, digest, elf_text, memset_targets
from stock_double import PICO_STARTUP, SPIKE_STARTUP, replace_shifts

POLICY = ("signed16", "signed16")


@dataclass(frozen=True)
class Width:
    """Independent upper bounds on the signed and unsigned widths of a word."""

    signed: int = 32
    unsigned: int = 32
    exact: int | None = None
    writers: frozenset = frozenset()

    def join(self, other):
        exact = self.exact if self.exact == other.exact else None
        return Width(max(self.signed, other.signed), max(self.unsigned, other.unsigned),
                     exact, self.writers | other.writers)


def constant(value):
    value &= MASK
    integer = signed(value, 32)
    signed_width = (integer if integer >= 0 else ~integer).bit_length() + 1
    return Width(signed_width, max(1, value.bit_length()), value)


def bounded(signed_width, unsigned_width=32):
    # An unsigned n-bit value always fits as a signed (n+1)-bit value.
    return Width(min(32, signed_width, unsigned_width + 1), min(32, unsigned_width))


UNKNOWN = Width()
ENTRY = (constant(0),) + (UNKNOWN,) * 31
LOAD_WIDTHS = {"lb": Width(8), "lh": Width(16), "lbu": Width(9, 8), "lhu": Width(17, 16)}
BITWISE = {"and": int.__and__, "or": int.__or__, "xor": int.__xor__}


def transfer(op, left, right, imm, pc):
    if op in LOAD_WIDTHS:
        return LOAD_WIDTHS[op]
    if op in {"lui", "auipc"}:
        return constant(imm if op == "lui" else pc + imm)
    if op in {"slt", "sltu", "slti", "sltiu"}:
        return Width(2, 1)
    if op in {"addi", "andi", "ori", "xori", "slli", "srli", "srai"}:
        right = constant(imm)
        op = op[:-1]
    if op in BITWISE:
        if left.exact is not None and right.exact is not None:
            return constant(BITWISE[op](left.exact, right.exact))
        # All high bits of a sign-extended operand equal its sign bit.
        # Applying the same bitwise operation to each keeps that property.
        unsigned_width = (min if op == "and" else max)(left.unsigned, right.unsigned)
        return bounded(max(left.signed, right.signed), unsigned_width)
    if op in {"add", "sub", "mul"}:
        if op == "add" and right.exact == 0:
            return left
        if op == "add" and left.exact == 0:
            return right
        if left.exact is not None and right.exact is not None:
            exact_ops = {"add": int.__add__, "sub": int.__sub__, "mul": int.__mul__}
            return constant(exact_ops[op](left.exact, right.exact))
        if op == "mul":
            return bounded(left.signed + right.signed, left.unsigned + right.unsigned)
        unsigned_width = max(left.unsigned, right.unsigned) + 1 if op == "add" else 32
        return bounded(max(left.signed, right.signed) + 1, unsigned_width)
    if op == "sra" and right.exact is None:
        # Every arithmetic shift count preserves an existing width bound.
        return bounded(left.signed, left.unsigned)
    if op in {"sll", "srl", "sra"} and right.exact is not None:
        shift = right.exact & 31
        if shift == 0:
            return left
        if left.exact is not None:
            if op == "sll":
                return constant(left.exact << shift)
            value = signed(left.exact, 32) if op == "sra" else left.exact
            return constant(value >> shift)
        if op == "sll":
            return bounded(left.signed + shift, left.unsigned + shift)
        if op == "srl":
            return bounded(32, max(1, left.unsigned - shift))
        unsigned_width = max(1, left.unsigned - shift) if left.unsigned < 32 else 32
        return bounded(max(1, left.signed - shift), unsigned_width)
    return UNKNOWN


def edges(pc, instruction, word, indirect):
    """Yield (successor, forget-registers) edges under the certified control flow."""
    op, rd, _, _, imm = instruction
    next_pc = (pc + 4) & MASK
    targets = ()
    if op in BRANCHES.values():
        yield (pc + imm) & MASK, False
    elif op == "jal":
        targets = ((pc + imm) & MASK,)
    elif op == "jalr":
        if word == RET:
            return
        targets = indirect[pc]
    if op in {"jal", "jalr"}:
        for target in targets:
            yield target, bool(rd)
        if rd:
            yield next_pc, True
    else:
        yield next_pc, False


def prove(words, *, entry_points=(), indirect_targets=None):
    """Run a forward fixed-point analysis over every declared entry and branch."""
    entry_points = set(entry_points)
    indirect = indirect_targets or {}
    certificate = discover(words, entry_points=entry_points, indirect_targets=indirect)
    gaps = list(certificate["analysis"]["unresolved_control_flow"])
    decoded = {pc: _decode(word) for pc, word in words.items()}
    roots = entry_points | {pc for pc in words if pc - 4 not in words}
    states = {}
    if not gaps:
        states = dict.fromkeys(roots, ENTRY)
        queue = deque(sorted(roots))
        queued = set(roots)
        while queue:
            pc = queue.popleft()
            queued.remove(pc)
            state = states[pc]
            op, rd, rs1, rs2, imm = decoded[pc]
            if rd:
                result = transfer(op, state[rs1] if rs1 is not None else UNKNOWN,
                                  state[rs2] if rs2 is not None else UNKNOWN, imm, pc)
                result = Width(result.signed, result.unsigned, result.exact, frozenset({pc}))
                state = (*state[:rd], result, *state[rd + 1:])
            for successor, forget in edges(pc, decoded[pc], words[pc], indirect):
                if successor not in words:
                    gap = {"pc": pc, "target": successor, "reason": "fallthrough_outside_text"}
                    if gap not in gaps:
                        gaps.append(gap)
                    continue
                candidate = ENTRY if forget else state
                previous = states.get(successor)
                if previous is not None:
                    candidate = tuple(a.join(b) for a, b in zip(previous, candidate))
                if candidate != previous:
                    states[successor] = candidate
                    if successor not in queued:
                        queue.append(successor)
                        queued.add(successor)

    sites = []
    for pc, (op, rd, rs1, rs2, _) in sorted(decoded.items()):
        if op != "mul":
            continue
        state = None if gaps else states.get(pc)
        operands = []
        for reg in (rs1, rs2):
            value = state[reg] if state is not None else UNKNOWN
            operands.append({
                "register": reg, "signed_bits": value.signed, "unsigned_bits": value.unsigned,
                "last_writers": [{"pc": writer, "op": decoded[writer][0]}
                                 for writer in sorted(value.writers)],
            })
        blockers = []
        if gaps:
            blockers.append("unresolved_control_flow")
        elif state is None:
            blockers.append("unreachable_from_declared_entries")
        elif not rd:
            blockers.append("discarded_result")
        else:
            blockers.extend(f"x{item['register']} signed16 bound unproved"
                            for item in operands if item["signed_bits"] > 16)
        sites.append({"pc": pc, "word": words[pc], "rd": rd, "operands": operands,
                      "signed16_pair": not blockers, "blockers": blockers})
    return {"control_flow_gaps": gaps, "sites": sites}


def replay():
    bundle = (ROOT / INPUTS).read_bytes()
    prior_path = SOFTWARE + "constant-operand-transfer.json"
    prior = json.loads((ROOT / prior_path).read_bytes())
    check(digest(bundle), prior["input_sha256"], "stock input bundle")
    source = json.loads(lzma.decompress(bundle))["programs"]["edn"]
    archived, = audit({"programs": {"edn": source}, "unavailable": {}}, digest(bundle))["programs"]
    elf = bytes.fromhex(source["linked_elf"])
    text, code, entries, _ = elf_text(elf)
    flat = bytes.fromhex(source["flat_image"])
    receipt_path = SOFTWARE + "edn-stock-double.json"
    receipt_bytes = (ROOT / receipt_path).read_bytes()
    receipt = json.loads(receipt_bytes)
    provenance = receipt["provenance"]
    for field, value in (
        ("receipt_sha256", archived["receipt_sha256"]),
        ("linked_spike_flat_sha256", digest(flat)),
        ("linked_spike_elf_sha256", digest(elf)),
        ("archived_spike_commit_log_sha256", archived["stock_trace"]["uncompressed_source_sha256"]),
    ):
        check(value, provenance[field], field)
    check(flat[8:12], SPIKE_STARTUP, "stock Spike mtvec instruction")
    stock = flat[:8] + PICO_STARTUP + flat[12:]
    check(digest(stock), provenance["stock_pico_flat_sha256"], "stock PicoRV32 flat image")
    upgraded, changes = replace_shifts(stock, text["base"], text["size"])
    check(digest(upgraded), provenance["control_pico_flat_sha256"], "upgraded PicoRV32 flat image")
    check(changes, [{key: value for key, value in row.items() if key != "roi_hits"}
                    for row in receipt["sites"]], "upgraded firmware substitutions")
    offset = receipt["text"]["elf_file_offset"]
    check(elf[offset:offset + len(code)], code, "stock linked ELF text file offset")
    upgraded_spike, _ = replace_shifts(flat, text["base"], text["size"])
    upgraded_elf = elf[:offset] + upgraded_spike[:len(code)] + elf[offset + len(code):]
    check(digest(upgraded_elf), provenance["control_spike_elf_sha256"], "upgraded linked Spike ELF")
    check(receipt["lut_delta"], 0, "upgrade LUT delta")
    check(receipt["ordered_roi_matches_archived_spike"], True, "stock Pico/Spike ROI equivalence")
    check(receipt["ordered_roi_pc_traces_equal"], True, "stock/upgraded Pico ROI equivalence")
    check(receipt["roi_pc_count"], archived["stock_trace"]["instructions_between_markers"], "ROI counts")

    counts = {site["pc"]: site["roi_hits"] for site in archived["sites"]}
    variants = {}
    for name, image in (("stock_spike", flat), ("upgraded_pico", upgraded)):
        words = from_flat(image, text["base"], text["size"])
        indirect = memset_targets(source, image, words)
        result = prove(words, entry_points=entries, indirect_targets=indirect)
        check({site["pc"]: site["word"] for site in result["sites"]},
              {site["pc"]: site["word"] for site in archived["sites"]}, "preserved low MUL encodings")
        for site in result["sites"]:
            site["roi_hits"] = counts[site["pc"]]
        timed = [site for site in result["sites"] if site["roi_hits"]]
        certified = [site for site in timed if site["signed16_pair"]]
        result.update({
            "flat_sha256": digest(image), "certified_indirect_jumps": sorted(indirect),
            "timed_mul_sites": len(timed), "timed_mul_hits": sum(counts.values()),
            "certified_timed_mul_sites": len(certified),
            "certified_timed_mul_hits": sum(site["roi_hits"] for site in certified),
            "uncertified_timed_mul_sites": len(timed) - len(certified),
            "uncertified_timed_mul_hits": sum(site["roi_hits"] for site in timed
                                            if not site["signed16_pair"]),
        })
        variants[name] = result
    return {
        "schema": "isaforge.edn_narrow_multiply.v1",
        "primary_operand_policy": POLICY,
        "input_path": INPUTS,
        "input_sha256": digest(bundle),
        "source_elf_sha256": digest(elf),
        "upgraded_spike_elf_sha256": digest(upgraded_elf),
        "source_receipt": source["receipt"],
        "source_receipt_sha256": archived["receipt_sha256"],
        "roi_counts": archived["stock_trace"],
        "upgraded_receipt": receipt_path,
        "upgraded_receipt_sha256": digest(receipt_bytes),
        "assumptions": [
            "Immutable RV32IM text, declared ELF entry/function/trap roots, conventional returns and certified memset indirect targets.",
            "Branches include both successors. Registers other than x0 start unknown at function entries, linked jump targets and call continuations.",
            "Loads use their architectural extension only. Memory contents and aliasing are outside this analysis.",
            "ROI counts come from the archived reduced Spike histogram. The prior stock-double receipt records ordered ROI equivalence for the PicoRV32 image.",
        ],
        "variants": variants,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    if len(os.sched_getaffinity(0)) != 1:
        parser.error("pin the audit to one CPU with taskset")
    print(json.dumps(replay(), indent=2))


if __name__ == "__main__":
    main()
