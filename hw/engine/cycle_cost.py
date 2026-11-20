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


def instruction_cycles(node):
    if node.value == "mul":
        return 40
    if node.value in ("mulh", "mulhsu", "mulhu"):
        return 72
    if node.value in ("sll", "srl", "sra", "slli", "srli", "srai"):
        amount = node.children[1]
        # Unknown low five bits: uniform 0..31 averages five shift iterations.
        if depends_on_input(amount):
            return 9
        return 4 + shift_steps(evaluate_formula(amount, 0, 0))
    return 3


@lru_cache(maxsize=4096)
def cycles_per_fusion(formula, size):
    counts = Counter(operations(parse_formula(formula)))
    if not len(counts) <= size <= sum(counts.values()) or size < 2:
        raise ValueError("Finder size does not match the expression's possible instruction counts")
    cost = sum(instruction_cycles(node) for node in counts)
    # When equal expression trees come from distinct instructions, size constrains
    # the number of duplicates. Use the cheapest extras if their identity is ambiguous.
    extra = sorted(instruction_cycles(node) for node, count in counts.items() for _ in range(count - 1))
    return cost + sum(extra[: size - len(counts)]) - 5


def estimated_cycles_saved(formula, size, saved):
    per_execution = cycles_per_fusion(formula, size)
    executions, remainder = divmod(saved, size - 1)
    if saved < 0 or remainder:
        raise ValueError("Placement savings must be a nonnegative multiple of size - 1")
    return executions * per_execution
