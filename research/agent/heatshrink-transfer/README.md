# New-application applicability: heatshrink decoder

The unchanged shift expert covers **0 of 24** static RV32 decoder computations. All **13 normalized-new** computations are also outside its scope. This workload therefore cannot demonstrate an expert accuracy gain: routing would preserve the baseline mechanically.

| Check | Result |
|---|---:|
| Extracted unique computations | 24 |
| New after recorded shift-count normalization | 13 |
| Expert-eligible computations | 0 |
| Fits / synthesis jobs | 0 / 0 |

Source: [heatshrink](https://github.com/atomicobject/heatshrink/tree/7d419e1fa4830d0b919b9b6a91fe2fb786cf3280), an embedded compression library, retained under its ISC license. Decoder compiled with GCC15.2, RV32IM, O2 and static allocation. The ELF was disassembled, never executed; memcpy/memset have dummy link addresses. Candidate visits are uniform, not measured hotness. Exact flags, hashes, all formulas and source-function names are in `applicability.json`; `build-evidence.zip` retains the ELF.

Selection used source computations and SHA256 ordering, with no predictions or labels. Normalization excludes known direct shift-count modulo32 duplicates; it is not a general semantic-independence proof.

**Decision:** retain the negative applicability result and do not spend synthesis compute to claim expert improvement here. The next application evaluation must report coverage of the complete extracted pool alongside accuracy. Broader structural coverage requires a separate frozen candidate and independent validation; this audit does not justify expanding the router or production promotion.

Replay compilation/extraction: `.venv/bin/python research/agent/heatshrink_applicability.py` (requires the recorded cross-compiler; existing evidence is protected against overwrite). No CPU speedup or application correctness claim.
