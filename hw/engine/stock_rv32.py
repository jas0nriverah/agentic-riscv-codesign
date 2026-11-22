"""Static RV32IM control-flow helpers for stock firmware proofs."""

from hashlib import sha256

from src.tracing import BRANCHES, decode as trace_decode, signed

MASK = 0xFFFFFFFF
RET = 0x00008067
BRANCH = frozenset(BRANCHES.values())
DIRECT = BRANCH | {"jal"}
MEMSET_SHA = "9e44be46b0fc8d89513c2d3382b9d0fe23ad571b35572b41ab32ceeb9c7be7f4"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def decode(word):
    """Decode RV32IM while rejecting reserved JALR and immediate shift forms."""
    opcode, funct3, funct7 = word & 0x7F, (word >> 12) & 7, word >> 25
    if (opcode == 0x67 and funct3 != 0
            or opcode == 0x13 and (funct3 == 1 and funct7 != 0
                                  or funct3 == 5 and funct7 not in (0, 32))):
        return "unknown", None, None, None, None
    return trace_decode(word)


def guard_entry(words, start, end, indirect_targets):
    """Reject any statically enumerated entry that bypasses the entry instruction."""
    entries = []
    for pc, word in words.items():
        if start <= pc < end:
            continue
        op, _, _, _, offset = decode(word)
        targets = ((pc + offset) & MASK,) if op in DIRECT else indirect_targets.get(pc, ())
        require(not any(start < target < end for target in targets),
                "External transfer targets the protected interior")
        if start in targets:
            entries.append(pc)
    if start - 4 in words:
        previous = words[start - 4]
        require(previous == RET or decode(previous)[:2] == ("jal", 0),
                "External code can fall through into the function")
    return sorted(entries)


def prove_leaf(words, start, end, *, indirect_targets=None, entry_points=(), expected_constant=None):
    """Validate a straight-line entered leaf with one conditional backedge.

    The caller must check whole-image control flow and certify indirect targets.
    Conventional RETs rely on the firmware ABI.
    """
    require(not any(start < entry < end for entry in entry_points),
            "External entry targets the protected interior")
    decoded = {pc: decode(words[pc]) for pc in range(start, end, 4) if pc in words}
    body = range(start, end, 4)
    require(start < end and start % 4 == end % 4 == 0
            and all(pc in decoded for pc in body) and words[end - 4] == RET,
            "Expected a contiguous leaf ending in a conventional return")
    controls = BRANCH | {"jal", "jalr", "unknown"}
    branches = [pc for pc in body if decoded[pc][0] in BRANCH]
    require(len(branches) == 1, "Expected one branch")
    latch, = branches
    header = latch + decoded[latch][-1]
    require(start < header < latch < end - 4 and header % 4 == 0
            and all(decoded[pc][0] not in controls for pc in body if pc not in (latch, end - 4))
            and all(decoded[pc][1] != 1 for pc in body),
            "Loop is not single-backedge straight-line leaf code")

    outside_entries = guard_entry(words, start, end, indirect_targets or {})

    loop = range(header, latch, 4)
    multiplies = [pc for pc in loop if decoded[pc][0] == "mul"]
    require(len(multiplies) == 1, "Expected exactly one scalar multiply")
    pc, = multiplies
    _, rd, rs1, rs2, _ = decoded[pc]
    require(rd and rs1 and rs2 and rs1 != rs2, "Unsupported multiply register aliases")

    bindings = []
    for reg, variable in ((rs1, rs2), (rs2, rs1)):
        if any(decoded[pos][1] == reg for pos in loop):
            continue
        writers = [pos for pos in range(start, header, 4) if decoded[pos][1] == reg]
        if len(writers) < 2:
            continue
        high, low = writers[-2:]
        op, _, _, _, upper = decoded[high]
        add, _, source, _, lower = decoded[low]
        if op == "lui" and add == "addi" and source == reg:
            value = (upper + lower) & MASK
            if expected_constant is None or value == expected_constant:
                bindings.append((reg, variable, high, low, value))
    require(len(bindings) == 1, "No unique preserved LUI/ADDI constant operand")
    const_reg, variable, high, low, constant = bindings[0]
    return {
        "entry": start, "end": end, "header": header, "backedge": latch,
        "external_direct_entries": outside_entries,
        "multiply_pc": pc, "rd": rd, "variable_reg": variable, "constant_reg": const_reg,
        "constant_writers": [high, low], "constant": constant,
    }


def memset_targets(words, entry_points, text, text_base, symbol):
    """Certify only the identical runtime-library memset with bounded internal dispatch."""
    if symbol is None:
        return {}
    start, size = symbol
    end = start + size
    base = start - text_base
    if (sha256(text[base:base + size]).hexdigest() != MEMSET_SHA
            or any(start < pc < end for pc in entry_points)):
        return {}
    # The first dispatch uses (15-a2), where the entry guard or mask bounds a2
    # to 0..15. The second uses (a4 & 15) on its nonzero tail path. Both land
    # in the same straight sequence of stores ending at the library RET.
    targets = {start + 0x54: range(start + 0x58, start + 0x98, 4),
               start + 0xC0: range(start + 0x58, start + 0x94, 4)}
    try:
        guard_entry(words, start, end, targets)
    except ValueError:
        return {}
    return targets


def formula_for_constant(constant):
    """Encode the RV32 constant with the discovery grammar's LUI/ADDI convention."""
    low = signed(constant & 0xFFF, 12)
    high = signed((constant - low) & MASK, 32)
    expression = f"lui({high})"
    if low:
        expression = f"addi({expression},{low})"
    return f"mul(in0,{expression})"


def control_flow(words, entry, entry_points, indirect_targets, *, runtime_symbol=None):
    """Validate the complete stock text and certify the supported mtvec initializer."""
    entries = set(entry_points)
    startup_csr = words.get(entry + 8, 0)
    trap_writer = None
    if startup_csr & 0xFFF07FFF == 0x30501073:
        high, low = (decode(words.get(pc, 0)) for pc in (entry, entry + 4))
        reg = (startup_csr >> 15) & 31
        require(reg and high[:2] == ("auipc", reg) and low[:3] == ("addi", reg, reg),
                "Cannot prove the startup trap vector")
        trap = (entry + high[-1] + low[-1]) & MASK
        require(trap in words and not entry < trap < entry + 12,
                "Startup trap vector is outside verified text or enters its own initializer")
        require(not any(entry < pc < entry + 12 for pc in entries),
                "External entry bypasses the trap initializer")
        guard_entry(words, entry, entry + 12, indirect_targets)
        if indirect_targets and runtime_symbol is not None:
            runtime_start, size = runtime_symbol
            require(not runtime_start < trap < runtime_start + size,
                    "Startup trap vector bypasses the certified runtime entry")
        entries.add(trap)
        trap_writer = entry + 8

    for pc, word in words.items():
        op, rd, rs1, _, offset = decode(word)
        successor = (pc + 4) & MASK
        if op in DIRECT:
            require((pc + offset) & MASK in words, f"Direct transfer exits verified text at {pc:#x}")
            require(op != "jal" or rd in (0, 1), f"Unsupported link register at {pc:#x}")
        if op == "jalr":
            require(word == RET or (pc in indirect_targets
                                    and all(target in words for target in indirect_targets[pc])),
                    f"Uncertified computed transfer at {pc:#x}")
        elif op == "unknown":
            instret_read = word & 0xFFFFF07F == 0xC0202073 and (word >> 7) & 31 != 1
            require(pc == trap_writer or instret_read,
                    f"Unsupported instruction at {pc:#x}")
        if rd == 1:
            # ABI stack restores and the certified runtime sequence can reinstate
            # a saved return address. Other explicit writes can manufacture one.
            require(op == "jal" or (op == "lw" and rs1 == 2)
                    or pc in indirect_targets
                    or (pc - 4 in indirect_targets and word == 0x00028093),
                    f"Uncertified return-address write at {pc:#x}")
        if (op != "jalr" or rd == 1) and (op, rd) != ("jal", 0):
            require(successor in words, f"Fallthrough or call return exits verified text at {pc:#x}")
    return entries
