# Nearest-training-cohort routing: limited coverage

The fixed distance rule passes the consumed nonregression checks, but selects the expanded model for only **one of102 circuits**. It therefore discards nearly all of the training-expansion gains. This is a narrow compatibility result, not a solution to the main underprediction problem.

| Endpoint | Current model | Distance-routed model |
|---|---:|---:|
| Boundary MAE, packed cells | 1.86137 | 1.85101 |
| Other six panel predictions | Reference | Exactly preserved |
| Standard subgroup budget counts | Reference | Unchanged |

The one switch is `add(addi(in0,-2147483648),slli(in1,30))`: nearest original distance0.10657 versus new-cohort distance0.07679. The two large unshifted/shift1 boundary underpredictions remain on the original model. The rule does not reliably identify where additional training helps.

Both distances use the original112-row population-standard-deviation scaling of the same eight semantic counts. Choose expanded only when its nearest new16 training example is strictly closer; ties preserve original. No target labels, threshold search or gate fitting. Plan358b0578 precedes replay. All source response files and subgroup definitions are hashed.

Two tests cover strict comparison, tie behavior, scaling and invalid inputs. The artifact retains every distance, decision and subgroup metric. The exact-input support and unchanged outside-domain responses come from the frozen experts. No new synthesis or fits; no promotion. These consumed panels were involved in earlier model development, so passing this check is not independent validation.

Next work should address distance geometry or learn routing using training-only held-out predictions. Do not relax the rule based on the two known evaluation errors or equate this tiny gain with the56% gain of unrestricted expanded inference.
