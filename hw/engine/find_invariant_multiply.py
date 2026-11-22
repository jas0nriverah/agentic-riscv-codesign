"""Find proved one-word replacements for timed RV32 loop-invariant MUL instructions."""

from hw.engine.stock_sites import patch_image, site_cli, site_report, stock_context
from hw.engine.stock_rv32 import formula_for_constant, prove_leaf

SCHEMA = "isaforge.stock-invariant-mul.v1"


def analyze(elf, raw_pcs, program, stock_flat=None):
    stock, words, indirect, entries, counts, control_error = stock_context(elf, raw_pcs, stock_flat)
    sites = []
    for start, end in stock.functions if control_error is None else ():
        try:
            proof = prove_leaf(words, start, end, indirect_targets=indirect, entry_points=entries)
        except ValueError:
            continue
        pc = proof["multiply_pc"]
        if counts[pc]:
            rd, variable = proof["rd"], proof["variable_reg"]
            sites.append({"formula": formula_for_constant(proof["constant"]), "pc": pc,
                          "runs": counts[pc], "stock_word": words[pc],
                          "custom_word": (2 << 25) | (variable << 15) | (rd << 7) | 0x0B,
                          "custom_rd": rd, "variable_reg": variable,
                          "constant": proof["constant"], "proof": proof})

    return stock, site_report(SCHEMA, elf, stock, raw_pcs, program, sites, control_error)


def main():
    site_cli(analyze, __doc__)


if __name__ == "__main__":
    main()
