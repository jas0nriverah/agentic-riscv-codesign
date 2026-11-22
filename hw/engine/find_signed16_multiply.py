"""Find executed RV32 MULs replaceable by the verified two-input signed-16 implementation."""

from hw.engine.stock_sites import site_cli, site_report, stock_context
from hw.engine.operand_widths import prove_decoded
from hw.engine.stock_rv32 import decode

SCHEMA = "isaforge.stock-signed16-mul.v1"
FORMULA = "mul(srai(slli(in0,16),16),srai(slli(in1,16),16))"
MUL = 0x02000033
CUSTOM = 0x0400000B
DECODE_MASK = 0xFE00707F


def analyze(elf, raw_pcs, program, stock_flat=None):
    stock, words, indirect, entries, counts, error = stock_context(elf, raw_pcs, stock_flat)
    sites = []
    if error is None:
        decoded = {}
        for pc, word in words.items():
            # stock_context certified each SYSTEM instruction. A CSR read overwrites rd
            # with an unconstrained value; the width pass must kill its previous bound.
            decoded[pc] = ("csr", word >> 7 & 31, None, None, None) if word & 127 == 0x73 else decode(word)
        result = prove_decoded(words, decoded, entries, indirect)
        if result["control_flow_gaps"]:
            raise ValueError("Incomplete signed-16 dataflow after verifying stock control flow")
        for site in result["sites"]:
            pc, word = site["pc"], site["word"]
            if counts[pc] and site["signed16_pair"]:
                sites.append(dict(formula=FORMULA, pc=pc, runs=counts[pc], stock_word=word,
                                  custom_word=(word & ~DECODE_MASK) | CUSTOM, operands=site["operands"]))
    report = site_report(SCHEMA, elf, stock, raw_pcs, program, sites, error)
    report["timed_mul_executions"] = sum(n for pc, n in counts.items() if words[pc] & DECODE_MASK == MUL)
    return stock, report


if __name__ == "__main__":
    site_cli(analyze, __doc__)
