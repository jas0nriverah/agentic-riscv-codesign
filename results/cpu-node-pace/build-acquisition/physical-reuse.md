# The 477 route requests cover 107 distinct core and seed pairs

With up to three paid requests, each policy's 32 program–cap trials open the same **107 distinct routes** under numeric seed order. A shared physical cache that starts empty per policy and allowance can serve 370 of the 477 logical route requests from earlier work in that campaign. The reduction is **77.6%** of route calls. Sharing between caps within a program alone leaves 136 routes. Sharing between programs at each cap alone leaves 398. The joint count consists of seven ten-seed prefixes, three eight-seed prefixes, one seven-seed prefix and one six-seed prefix. [First-demand ledger and archive hashes](physical-reuse.json) · [Cold stage replay](stage-costs.json)

| Three-request policy | Paid slots | Simulations, cold → shared | Integrated maps, cold → shared | Seed routes, cold → shared |
|---|---:|---:|---:|---:|
| Fixed point ordering | 84 | 84 → 23 | 53 → 12 | 477 → 107 |
| Point order with optimistic cycle bound | 62 | 62 → 16 | 62 → 13 | 477 → 107 |
| Frozen expected improvement | 53 | 53 → 15 | 53 → 12 | 477 → 107 |
| Strict point cap plus cycle bound | 53 | 53 → 15 | 53 → 12 | 477 → 107 |

For one paid request, each policy uses 28 slots across 32 trials. The corresponding totals are **28 → 9** simulations, **28 → 7** integrated maps and **273 → 68** seed routes. Each policy and allowance starts with an empty cache. The fixed-order mapping and route counts also match the earlier base217 seed-order audit at both allowances. [Prior fixed-order comparison](../stock-seed-order.json) · [Earlier cross-program reuse audit](../core-reuse.json)

The audit first reruns the staged trace with independent cold decision state for every program and cap. It checks the full receipt, including the strict diagnostic's requests, all gate actions, seed-prefix lengths and verified endpoints. It then schedules those same demands in program name order and ascending cap order, keeping the original candidate and seed order inside each trial. A physical operation runs at its first demand. Later demands retrieve only the requested result. For example, a trial whose gate stops at seed 7 cannot see seed 8 even when the cache already has it. A cached result still uses the policy's paid candidate slot, and an incumbent still needs ten logically opened seeds. A simulation is shared only for the same program and core. The baseline and separate verification overhead are outside the counts. [Staged evaluator](../../../scripts/replay_staged_routing.py) · [Measurement gate](../../../hw/engine/route_gate.py)

Each reused map and route refers to one archived singleton build receipt for the PicoRV32 sequential multiplier configuration and the integrated engine flow. The audit verifies the ordered formula ID and slot layout against the engine planner, reconciles the receipts with the archived sweep, and indexes routes by that core and numeric seed. The archive already stores one physical build per core across programs. Its rounded seed clocks come from that build. A native deployment would require an exact match on generated and base RTL, device and constraints, tool binaries and invocation settings, and the mapped netlist for each cached route. Program simulations also require the same firmware and simulator inputs. The archived receipts lack the tool and netlist hashes needed to certify those matches across build sessions. These counts estimate work under reuse within the archived campaign. The audit ran zero new hardware builds and collected no mapping, routing or simulation wall-time measurements. [Measurement engine](../../../hw/engine/README.md) · [Archive identity audit](../../../scripts/pace-research/core_reuse_audit.py)

Reproduce with Python 3.11 on an allocated CPU.

```sh
set -o pipefail
taskset -c "$cpu" python3 -B scripts/pace-research/acquisition_physical_reuse.py |
    cmp - results/cpu-node-pace/build-acquisition/physical-reuse.json
```
