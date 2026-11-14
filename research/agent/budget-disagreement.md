# Budget disagreement: defer instead of guessing

The new acquisition-model failures are measured 65-cell comparison circuits crossing the 64-cell threshold. Active selection changes one prediction from 64.075 to 63.79; random selection changes three previously rejected cases to predictions between 63.03 and 63.82. A modest numerical change can therefore worsen feasibility decisions despite lower aggregate MAE.

The implemented policy compares incumbent and candidate classifications at caps 32/64/128. If any classification differs, the circuit returns `needs_measurement` with **no acceptance decision**. Otherwise it keeps the shared classification. It does not add a tuned margin, change area estimates, or claim calibrated uncertainty.

| Replay over 131 circuit records | Active candidate | Random candidate |
|---|---:|---:|
| Requests for target measurement | 3 | 7 |
| Automatic cap32 false accepts | 2 | 2 |
| Automatic cap64 false accepts | 7 | 6 |
| Automatic cap128 false accepts | 0 | 0 |

The policy would defer the newly introduced crossing mistakes. It **does not detect shared wrong decisions**: cap32/cap64 false acceptances remain. Automatic error counts cannot increase relative to the incumbent because every conflicting classification abstains. This is a mechanical consequence of a smaller automatic-decision set, not improved regression accuracy or a guarantee on conditional risk. The JSON includes automatic acceptance/rejection denominators and deferred counts for every panel and cap. Counts across caps can refer to the same circuit and must not be added as independent failures.

This is retrospective replay of already measured circuits, not fresh measurement or deployment latency evidence. Real use would require completed synthesis/packing before resolving a deferred case; deferred records are not counted as model-correct predictions. No default inference or hardware policy is changed. Four tests cover exact thresholds, no decision while deferred, shared errors, and invalid prediction rejection.

[Full decisions, formulas, denominators and source hashes](budget-disagreement.json). The next experiment should evaluate a fixed selective-measurement policy on new application circuits and report both measurement cost and remaining automatic errors. The unresolved shared failures require improved labels/models or broader measurement, not confidence in model agreement alone.
