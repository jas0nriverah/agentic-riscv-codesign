"""Straight-line estimates for the sequential-MUL, two-stage-shift PicoRV32."""

from collections import Counter
from functools import lru_cache

from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula


def operations(node):
    if node.children:
        yield node
        for child in node.children:
            yield from operations(child)


def shift_steps(amount):
    return (amount & 31) // 4 + (amount & 3)


def depends_on_input(node):
    return node.value in ("in0", "in1") or any(depends_on_input(child) for child in node.children)


def instruction_cycles(node, *, upper_bound=False):
    if node.value == "mul":
        return 40
    if node.value in ("mulh", "mulhsu", "mulhu"):
        return 72
    if node.value in ("sll", "srl", "sra", "slli", "srli", "srai"):
        amount = node.children[1]
        # Unknown low five bits: uniform 0..31 averages five shift iterations.
        if depends_on_input(amount):
            return 4 + shift_steps(31) if upper_bound else 9
        return 4 + shift_steps(evaluate_formula(amount, 0, 0))
    return 3


@lru_cache(maxsize=4096)
def cycles_per_fusion(formula, size, *, upper_bound=False):
    counts = Counter(operations(parse_formula(formula)))
    if not len(counts) <= size <= sum(counts.values()) or size < 2:
        raise ValueError("Finder size does not match the expression's possible instruction counts")
    costs = {node: instruction_cycles(node, upper_bound=upper_bound) for node in counts}
    cost = sum(costs.values())
    # The finder size fixes the duplicate count, but can leave their identity
    # ambiguous. The point uses the cheapest extras and the bound the costliest.
    extra = sorted((costs[node] for node, count in counts.items() for _ in range(count - 1)),
                   reverse=upper_bound)
    return cost + sum(extra[: size - len(counts)]) - 5


def estimated_cycles_saved(formula, size, saved, *, upper_bound=False, scalar_mul_runs=0,
                           scalar_mul_service_cycles=5):
    """The upper bound maximizes operand latency and ambiguous duplicates within this cost model."""
    if scalar_mul_runs:
        node = parse_formula(formula)
        if (type(scalar_mul_runs) is not int or scalar_mul_runs < 1 or size != 1 or saved != 0
                or type(scalar_mul_service_cycles) is not int
                or node.value != "mul"):
            raise ValueError("Invalid one-word scalar multiply replacement")
        stock_service = instruction_cycles(node)
        if not 0 < scalar_mul_service_cycles <= stock_service:
            raise ValueError("Invalid one-word scalar multiply service cost")
        return scalar_mul_runs * (stock_service - scalar_mul_service_cycles)
    if scalar_mul_service_cycles != 5:
        raise ValueError("A scalar multiply service cost requires executed scalar replacements")
    per_execution = cycles_per_fusion(formula, size, upper_bound=upper_bound)
    executions, remainder = divmod(saved, size - 1)
    if saved < 0 or remainder:
        raise ValueError("Placement savings must be a nonnegative multiple of size - 1")
    return executions * per_execution


def software_cycle_headroom(stock_cycles, software_cycles, optimistic_cycles_saved):
    """Price a prebuild saving against verified software on the same CPU and workload.

    The caller must match the candidate inventory to the firmware measured at
    stock_cycles and verify the software comparison. Use equal stock and
    software cycles when the inventory already targets the faster firmware.
    """
    if (any(type(value) is not int for value in (stock_cycles, software_cycles, optimistic_cycles_saved))
            or not 0 < software_cycles <= stock_cycles
            or not 0 <= optimistic_cycles_saved < stock_cycles):
        raise ValueError("Invalid comparable stock, software, or optimistic saved cycles")
    optimistic_candidate_cycles = stock_cycles - optimistic_cycles_saved
    return {
        "optimistic_candidate_cycles": optimistic_candidate_cycles,
        "required_clock_ratio": optimistic_candidate_cycles / software_cycles,
        "could_beat_software_at_stock_clock": optimistic_candidate_cycles < software_cycles,
    }


def reconciled_shift_placement(row):
    """Require an explicit no-gap receipt and matching finder and executed placement counts."""
    has_gap = "gap" in row or "gap_reasons" in row
    unknown_key = "unmatched_static_legal_sites_with_unknown_runs"
    has_unknown_count = unknown_key in row
    try:
        size = int(row["size"])
        saved = int(row["placeable_saved"])
        sites = int(row["placeable_sites_executed"])
        return (
            (has_gap or has_unknown_count)
            and (not has_gap or (int(row["gap"]) == 0 and row["gap_reasons"] == ""))
            and (not has_unknown_count or int(row[unknown_key]) == 0)
            and size >= 2
            and saved % (size - 1) == 0
            and 0 < sites <= saved // (size - 1)
            and int(row["finder_saved"]) == saved
            and int(row["finder_sites"]) == sites
        )
    except (KeyError, TypeError, ValueError):
        return False
