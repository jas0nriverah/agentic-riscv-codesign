# Acceptance margin: development stress test

A one-sided margin removes the five observed false acceptances by deferring62 previously accepted circuit–cap pairs. It does not improve point predictions or repair false rejections.

| Policy | Accept | Reject | Unresolved | False accept | False reject |
|---|---:|---:|---:|---:|---:|
| Unchanged point model | 495 | 225 | 96 | 5 | 11 |
| Leave-panel-out margin | 433 | 225 | 158 | 0 | 11 |

For each held-out panel, the margin is the maximum positive residual `max(0, measured − predicted)` among supported circuits in the other six panels. It is10.562 cells for the xxHash panel and14.196 cells elsewhere. Accept only if prediction plus margin is within the cap; retain the original rejection when prediction exceeds the cap; otherwise return unresolved. Unsupported predictions stay unresolved. No lookup of the held-out panel's labels occurs during margin selection.

The five prevented false acceptances account for only five of the62 new unresolved pairs;57 previously correct acceptances are deferred. Rejection and false-rejection counts stay unchanged by construction. This is a real coverage cost, not an ML accuracy gain. Counts pool102 circuits across eight caps (816 pairs), not816 independent examples.

**Development evidence only.** All seven panels were consumed in model selection. Caps include previously observed failures. These are hand-built and application-derived samples, not an established exchangeable calibration/test sample. Zero observed false acceptances is not a safety certificate, and this is not an implementation or verification of a conformal coverage theorem. The maximum-residual rule was specified before this run without a threshold search; the experiment remains post-hoc overall.

Five tests verify held-out-label exclusion, missing calibration handling, cap equality, abstention semantics, unchanged rejections and invalid inputs. Source hashes, margins, calibration counts and every panel/cap result are in `outcome.json`. No new fits, synthesis or production promotion. The reserved16 circuits remain unmeasured.

Next: evaluate a bounded measurement allocation among these unresolved cases, comparing against boundary proximity at the same measurement budget. Report residual unresolved demand and false rejections rather than replacing every abstention with an assumed free measurement. Independent sampling is still needed before making a calibrated-risk claim.
