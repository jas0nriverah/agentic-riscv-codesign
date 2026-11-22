# Route scheduling can save at most 47 of the 477 remaining seed routes

Knowing the best candidate in advance and measuring it first still costs **477 routes** with numeric seed order. Also knowing each candidate’s slowest seeds brings the count to **430**, a saving of **47 routes (9.85%)**. All three schedules certify the same published best score at all 32 program–budget combinations. This is a hindsight ceiling for the empirical policy’s 53 already-charged requests, with a fresh physical cache in each trial. It assumes the repository’s staged ten-seed gate and its existing stock fallback. [Charged decisions](decisions.json) · [Original stage costs](stage-costs.json) · [Replay and per-candidate bounds](route-bound.json)

| Program, summed over four LUT caps | Original order | Winner first, numeric seeds | Winner first, slowest seeds first | Maximum routes saved |
|---|---:|---:|---:|---:|
| AHA-Mont64 | 68 | 68 | 64 | 4 |
| CRC32 | 40 | 40 | 40 | 0 |
| EDN | 40 | 40 | 40 | 0 |
| Huffbench | 96 | 96 | 88 | 8 |
| Matmult-int | 0 | 0 | 0 | 0 |
| Nettle-AES | 40 | 40 | 40 | 0 |
| Nettle-SHA256 | 112 | 112 | 88 | 24 |
| WikiSort | 81 | 81 | 70 | 11 |
| **Total** | **477** | **477** | **430** | **47** |

The 28 faster-than-stock winners each require ten verified seeds. All 25 other candidates pass the cycle and area checks even when compared immediately against the final winner. Each needs at least six routes. All 25 can be safely stopped at six by measuring their six slowest clocks first, giving the attained minimum **28 × 10 + 25 × 6 = 430**. All four stock-only Matmult-int prefixes have zero charged candidates. Winner-first changes request order only in the four WikiSort trials, with zero net route savings at each cap. Nettle-SHA256 supplies 24 of the 47 possible savings. [Actions and clocks policy](route-bound.json)

For any six opened clocks, the gate’s optimistic median equals the mean of their fifth and sixth smallest values, including the repository’s rounding allowance. If seven through nine opened clocks trigger a stop, retaining only their lowest six yields the same bound. Thus the six lowest available clocks give the earliest possible clock stop. If those cannot stop a candidate, ten clocks are required. The replay also tests possible six-seed subsets against the exact gate. A losing candidate that fails the cycle or area check would require zero seed routes. The strongest verified incumbent gives the earliest possible prune. A tied faster winner, if present, would still require at least one complete ten-seed verification; the checker compares which tied candidate pays that cost. All faster endpoints here have one winner. At every pruned prefix the full archived score was no higher than the incumbent, and every incumbent promotion followed full verification. [Gate](../../../hw/engine/route_gate.py) · [Audit script](../../../scripts/pace-research/acquisition_route_bound.py)

Reproduce on an allocated CPU with Python 3.11. The numeric replay also checks every original gate action and route count against the prior stage-cost receipt. The audit used 1.62 seconds elapsed, 1.55 seconds user and 0.02 seconds system, without running a simulator, mapper, router or model fit.

```sh
taskset -c "$cpu" python3 -B scripts/pace-research/acquisition_route_bound.py > "$scratch/route-bound.json"
cmp "$scratch/route-bound.json" results/cpu-node-pace/build-acquisition/route-bound.json
```
