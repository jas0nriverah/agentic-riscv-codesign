# Team decisions (draft)

Each branch made these choices on its own. This list proposes one answer for each so every track runs on the same setup. A proposal is adopted unless someone objects. "In code" means main already works this way.

| # | Decision | Proposal | Status |
|---|---|---|---|
| 1 | Platform | RV32IM PicoRV32 on iCE40 HX8K ([hw/](../hw/README.md)), main's build of the 8 Embench-IoT programs | in code; `hardware/` is the earlier RV32I experiment |
| 2 | Tools | xPack GCC 15.2.0-1, Spike f8a060b7, OSS CAD Suite 2026-10-19, Python from `./start.sh` | in code: make prefers them; `make hw-tools` shows what is used |
| 3 | Clock | speedup = (base cycles × T_base) / (new cycles × T_new), T_new = max(T_base, routed period) | in code: hw rows and isaforge selection both use it |
| 4 | Multiplier | PicoRV32's sequential multiplier for main results; recheck the top picks with the fast one | in code; fast-mul probe done |
| 5 | Handoff | `candidate_id = sha256(json([benchmark, canonical_formula]))`; finder → hw → isaforge rows with `area` = LUT4 over the stock core | in code: `make hw-select` |
| 6 | Budget | up to 3 custom instructions on one core, one total LUT cap, the same number of hardware measurements per method | open: LUT cap and measurement count |
| 7 | crc32 `rand_beebs` | leave Embench unchanged; label each candidate's function; report results with and without test-setup code | open |
| 8 | Final experiment | one frozen, hardware-measured pool; frequency, merit, random, active learning, the LLM agent and the oracle under the same budget | partly: all but the agent run with `make hw-select`; the agent is on `ai-guided-ml` |

## Agent scope

- The agent picks candidates through tools; the harness enforces the budget and logs every call.
- It is compared against active learning with the same predictor and budget.
- If the agent does not beat active learning, that is reported as a result.
- If the agent is cut for time, that is reported as a limitation.

## Already fixed on the way

- The rewriter's root rule ignored that members are deleted on fusion. Fixed 2026-11-13; no site in the 8 programs is skipped for placement anymore, only for library code or linker-filled immediates. See [hw/engine/README.md](../hw/engine/README.md#known-limits).
- `src/candidates.py` used a hard-coded objdump name. The Makefile now passes the one that matches the compiler.
- `hw/isaforge/` was a copy of isaforge's formula parser and RTL generator. hw now imports the main package.
