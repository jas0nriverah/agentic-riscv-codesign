"""Discover constant operands of stock RV32IM low-word MUL instructions."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from tracing import BRANCHES, decode, signed

MASK = 0xFFFFFFFF
RET = 0x00008067
DIRECT = frozenset(BRANCHES.values()) | {"jal"}
CONTROL = DIRECT | {"jalr", "unknown"}


def from_flat(image, text_base, text_size):
    """Decode a flat image whose first byte belongs to the executable section."""
    if (not 0 <= text_base <= MASK or text_base % 4 or text_size % 4
            or not 0 <= text_size <= len(image) or text_base + text_size > MASK + 1):
        raise ValueError("Expected an aligned executable section within the flat image")
    return {text_base + offset: int.from_bytes(image[offset:offset + 4], "little")
            for offset in range(0, text_size, 4)}


def formula_for_constant(constant):
    """Encode the RV32 constant with the discovery grammar's LUI/ADDI convention."""
    low = signed(constant & 0xFFF, 12)
    high = signed((constant - low) & MASK, 32)
    expression = f"lui({high})"
    if low:
        expression = f"addi({expression},{low})"
    return f"mul(in0,{expression})"


def _decode(word):
    """Recognize fallthrough system operations and reject malformed base encodings."""
    opcode, funct3, funct7 = word & 0x7F, (word >> 12) & 7, word >> 25
    if opcode == 0x73 and funct3 in (1, 2, 3, 5, 6, 7):
        return "csr", (word >> 7) & 31, None, None, None
    if opcode == 0x0F and funct3 in (0, 1):
        return "fence", None, None, None, None
    if (opcode == 0x67 and funct3 != 0
            or opcode == 0x13 and (funct3 == 1 and funct7 != 0
                                  or funct3 == 5 and funct7 not in (0, 32))):
        return "unknown", None, None, None, None
    return decode(word)


def discover(words, *, entry_points=(), indirect_targets=None):
    """Find same-block constants in complete, immutable, aligned linked text.

    Supply all externally reachable entry PCs, including exception/interrupt
    entries if present, and the complete target set of each certified computed
    jump. Conventional RETs return to in-image call continuations. Execution
    starts only at the declared entries or a text range start. Synchronous traps
    are assumed either to terminate execution or to resume at a declared entry.
    Unknown instructions and unresolved transfers suppress all proofs because
    they may introduce unaccounted entries.
    """
    if any(pc < 0 or pc > MASK or pc % 4 or not 0 <= word <= MASK for pc, word in words.items()):
        raise ValueError("Expected aligned RV32 addresses and 32-bit instruction words")

    pcs = sorted(words)
    decoded = {pc: _decode(words[pc]) for pc in pcs}
    blocks = set(entry_points)
    if blocks - words.keys():
        raise ValueError("Declared entry is outside executable text")
    indirect = indirect_targets or {}
    if any(pc not in decoded or decoded[pc][0] != "jalr" for pc in indirect):
        raise ValueError("Indirect target certificates must name JALR instructions")

    unresolved = []
    for pc, (op, _, _, _, offset) in decoded.items():
        if pc - 4 not in words:
            blocks.add(pc)
        successor = (pc + 4) & MASK
        if op in CONTROL and successor in words:
            blocks.add(successor)

        targets = ()
        if op in DIRECT:
            targets = ((pc + offset) & MASK,)
        elif pc in indirect:
            targets = tuple(indirect[pc])
            if not targets:
                unresolved.append({"pc": pc, "reason": "empty_indirect_target_set"})
        elif op == "jalr" and words[pc] != RET:
            unresolved.append({"pc": pc, "reason": "uncertified_indirect_transfer"})
        elif op == "unknown":
            unresolved.append({"pc": pc, "reason": "unknown_instruction"})

        for target in sorted(set(targets)):
            if target not in words:
                unresolved.append({"pc": pc, "target": target, "reason": "target_outside_text"})
            else:
                blocks.add(target)

    zero = (0, ())
    registers = {0: zero}
    sites = []
    for pc, (op, rd, rs1, rs2, immediate) in decoded.items():
        if pc in blocks:
            registers = {0: zero}
            block_entry = pc

        if op == "mul":
            operands = []
            for reg in (rs1, rs2):
                constant, writers = registers.get(reg, (None, ()))
                if unresolved and reg:
                    constant, writers = None, ()
                operands.append({"register": reg, "constant": constant, "writers": list(writers)})
            known = [operand for operand in operands if operand["constant"] is not None]
            candidates = []
            if unresolved:
                status = "unresolved_control_flow"
            elif rd == 0:
                status = "discarded_result"
            elif len(known) == 2:
                status = "no_variable_operand"
            elif not known:
                status = "no_constant_operand"
            else:
                status = "proved"
                operand, = known
                constant, reg = operand["constant"], operand["register"]
                candidates.append({"constant": constant, "constant_reg": reg,
                                   "variable_reg": rs2 if reg == rs1 else rs1,
                                   "constant_writers": operand["writers"],
                                   "formula": formula_for_constant(constant)})
            sites.append({"pc": pc, "word": words[pc], "rd": rd, "block_entry": block_entry,
                          "status": status, "operands": operands, "candidates": candidates})

        if rd:
            source = registers.get(rs1)
            registers.pop(rd, None)
            if op == "lui":
                registers[rd] = (immediate & MASK, (pc,))
            elif op == "addi" and source is not None:
                value, writers = source
                registers[rd] = ((value + immediate) & MASK, (*writers, pc))

    return {"sites": sites, "analysis": {"block_entries": sorted(blocks),
                                        "unresolved_control_flow": unresolved}}
