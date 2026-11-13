# Team decisions (draft)

Each branch made these choices on its own. This list proposes one answer for each so every track runs on the same setup. A proposal is adopted unless someone objects.

| # | Decision | Proposal | Status |
|---|---|---|---|
| 1 | Platform | RV32IM, PicoRV32 on iCE40 (Yuuto's flow), the 8 Embench-IoT programs | hardware track uses it; ML track is on RV32I with its own core |
| 2 | Compiler | xPack `riscv-none-elf-gcc` 15.2.0-1 for everyone | Makefile prefers it; GCC 16 changes the candidates in 6 of 8 programs |
| 3 | Multiplier | PicoRV32's default sequential multiplier for main results; recheck the top picks with the fast one | hw uses the sequential one; fast-mul probe done |
| 4 | Budget | up to 3 custom instructions on one core, one total LUT cap, the same number of hardware measurements per method | open: LUT cap and measurement count |
| 5 | Handoff | `candidate_id = sha256(json([benchmark, canonical_formula]))` plus site PCs and the root PC | hw uses this id; finder outputs PCs and symbols |
| 6 | crc32 `rand_beebs` | leave Embench unchanged; label each candidate's function; report results with and without test-setup code | open |
| 7 | Final experiment | one frozen, hardware-measured candidate pool; frequency, random, active learning, ML, oracle and the LLM agent, all under the same budget | open: the agent and the selection code are on `ai-guided-ml`, not main |

## Agent scope

- The agent picks candidates through tools; the harness enforces the budget and logs every call.
- It is compared against active learning with the same predictor and budget.
- If the agent does not beat active learning, that is reported as a result.
- If the agent is cut for time, that is reported as a limitation.

## Already fixed on the way

- The rewriter's root rule ignored that members are deleted on fusion. Fixed 2026-11-13; no site in the 8 programs is skipped for placement anymore, only for library code or linker-filled immediates. See [hw/engine/README.md](../hw/engine/README.md#known-limits).
- `src/candidates.py` used a hard-coded objdump name. The Makefile now passes the one that matches the compiler.
