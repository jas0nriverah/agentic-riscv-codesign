# Extreme-shift boundary stress

**The unrestricted commuted-addition extension fails the complete gate.** Pooled accuracy and false acceptances improve, but both large-shift subgroups regress. No promotion or post-result model change.

| Metric | Prior targeted router | Commuted addition extension |
|---|---:|---:|
| Estimates / circuits | 16/16 | 16/16 |
| MAE, packed cells | 8.906971 | 4.958604 |
| Worst underprediction | 36.888159 | 17.551046 |
| Worst overprediction | 15.618965 | 10.321489 |
| Cap64 false acceptances | 2 | 0 |
| Cap64 false rejections | 1 | 1 |
| Other budget-error counts | 0 | 0 |

| Subgroup | Prior MAE | Candidate MAE | Prior worst overprediction | Candidate worst overprediction |
|---|---:|---:|---:|---:|
| Unshifted, reversed input order | 17.047838 | 7.758973 | 15.618965 | 6.719139 |
| Shift1 | 16.415920 | 6.852938 | 15.439764 | 5.970127 |
| Shift30 | 1.412190 | 2.847517 | 2.826186 | 10.321489 |
| Shift31 | 0.751937 | 2.374989 | 1.649526 | 8.574433 |

All cases use constants1, -1, 2147483647 or -2147483648. Both arms return16 estimates with no abstentions: coordinate-range inclusion failed to identify poor accuracy in the large-shift subgroups. Better pooled metrics and zero false acceptances do not erase these regressions or the remaining false rejection.

## Protocol and evidence

Protocol at `bba5d043`; predictions, original-formula features and model bytes frozen at `14d892af` before labels. All16 normalized formulas were absent from recorded history; this check is not semantic equivalence testing. Zero fits,16 partial-synthesis extractions,16 full synthesis/pack measurements,one worker and5,696 sampled RTL comparisons. Twelve router/interface tests pass.

`commuted_add_boundary.py audit` authenticates hashes, reconstructs features, checks feature/measurement RTL identity, verifies packed counts against netlists/logs, and exactly replays both saved response sets. `audit.json` preserves all four failed endpoints and common-case denominators. No circuits were replaced or dropped.

## Next decision

Keep the successful moderate-shift and LZ4 results with their original scope, but reject unrestricted use of the commuted extension. Investigate the near-width shifts and extreme constant patterns before choosing training coverage or an uncertainty rule. Any revised restriction based on these labels is post-hoc and needs a new frozen evaluation; simply narrowing the rule to remove these failures would not validate generalization. No deployment-safety or CPU-performance claim.

## Agent review

The addition-pipeline review now pins revision `b49ca83a` and recomputes these boundary outcomes alongside the earlier synthetic and LZ4 panels. Its decision is `reject_unrestricted_commuted_extension`, with four cited subgroup regressions and execution disabled. The retained `agent-answer.json` demonstrates that the positive pooled results do not override that decision. Eight review tests pass, including fabricated promotion text and tampered prediction evidence; prior scope-specific gains remain visible in the linked reports.
