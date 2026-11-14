# Consumed pre-LUT development corpus

64 unique formulas from reverse-subtraction coverage training/test, broad-constant validation and carry-boundary validation. All targets are previously measured packed logic-cell labels. No new targets were synthesized.

`outcome.json` records formulas, unsigned constants, circuit-form groups, labels,20 compact features,1,024 graph features and source hashes. `evidence.zip` retains pre-LUT netlists for all64 cases and RTL/scripts/logs for48 new partial-synthesis runs. The remaining16 netlists are reused from the pinned mapping probe. One worker,19.82seconds for construction.

This corpus is development-only. Feature transformations never receive target labels, but representation design used these consumed experiments. Any final accuracy claim requires new circuits after model selection.
