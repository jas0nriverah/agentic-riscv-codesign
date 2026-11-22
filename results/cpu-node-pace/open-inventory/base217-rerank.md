# Frozen base217 on the full archived inventory

The exact release cache supports **339 of 348 workload entries** and **301 of 309 distinct formulas**. The archived resource ridge has forecasts for those same 339 entries. Across the eight programs and four LUT4 caps, substituting frozen base217 changes the first request and the membership of the first three requests in **three of 32 scenarios** under ordinary placement. Early capture produces the same three changes. [Forecast coverage and every request prefix](base217-rerank.json)

| Program | Exact forecasts / inventory entries | Positive placements in the shared forecast pool | Cap with first and first-three changes in both placement modes |
|---|---:|---:|---:|
| AHA-Mont64 | 20 / 20 | 18 | |
| CRC32 | 16 / 17 | 15 | +500 |
| EDN | 24 / 24 | 17 | +100 |
| Huffbench | 20 / 20 | 17 | |
| matmult-int | 1 / 1 | 0 | |
| Nettle-AES | 51 / 52 | 46 | |
| Nettle-SHA256 | 67 / 67 | 58 | |
| WikiSort | 140 / 147 | 78 | +500 |

At +500, base217 drops the same two constant-multiplier cores from the CRC32 and WikiSort first-three requests. CRC32 moves its add-and-mask candidate first, and WikiSort moves its shift-and-add candidate first. At +100, EDN adds core `4cb53bc9f1b4` and moves it to the first position. The comparisons use the same held-out integration offsets, cost model, tie-breaks and positive-placement candidates for each pair of rankings. The ordering puts predicted cap overshoot first, followed by modeled cycles saved, retirements saved and formula. [CRC32 placements](crc32.json) · [EDN placements](edn.json) · [WikiSort placements](wikisort.json)

Five of the nine missing entries have positive placements in both modes. One is the AES lookup address expression and four are WikiSort bit operations. They have no exact release descriptor and no archived ridge forecast. Both rankings exclude them. The other four missing entries have zero modeled cycle savings in both modes. The receipt identifies all nine by formula and workload identity. [Exact cache coverage and misses](base217-rerank.json)

Among the 339 authenticated forecasts, 265 match a base217 fitting formula and a full feature vector, and 279 match a selected 217-feature vector. All 69 prior shortlist points and their fitting overlaps reproduce exactly. The workload-and-formula holdout applies to the integration offset. The frozen isolated-area model still has the recorded training overlap. These are request-order results using uncalibrated forecasts. [Original shortlist and fitting overlap](../base217-shortlist.md)

The replay validates all inventory identities against the archived placement list, verifies the frozen cache keys and model hashes, and uses only the cached 336-feature vectors. It performs zero fits, native feature extractions, or hardware builds. The result reproduced byte for byte with the pinned inference environment. [Replay script](../../../scripts/pace-research/open_inventory_base217.py) · [Pinned environment and cache](../portable-inference/README.md)

```sh
PYTHONPATH=. taskset -c "$cpu" "$model_py" scripts/pace-research/open_inventory_base217.py \
  | cmp - results/cpu-node-pace/open-inventory/base217-rerank.json
```
