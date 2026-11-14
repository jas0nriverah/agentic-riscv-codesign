# Regime-aware development model

Eight linear features extend the carry-prefix model with left-shift parity and short-carry regime indicators. One least-squares fit uses 31 eligible consumed measurements: the original 16 training examples plus the 16 broad-constant examples, excluding the all-ones case. This deliberately converts the previous validation panel into development data.

| Development replay | Packed-cell MAE | Budget mistakes |
|---|---:|---:|
| Original 16-case coverage test | 0.02917 | 0 |
| Consumed broad-constant panel, now training | 0 | 0 |

The original-test remainder comes from the unchanged all-ones fallback. These are post-selection development results, not independent accuracy gains. The exact fit on the broad-constant panel is training performance.

The short-carry threshold is a hypothesis based on effective width minus two. The data identify coefficients but do **not** identify that threshold: multiple boundaries fit the observed long-prefix sample equally well. Independent boundary testing is essential before any promotion. No application-transfer, universal cell-cost, or calibrated safety claim is supported.

Next validation must target unseen trailing-one lengths around the hypothesized boundaries across all four forms, freeze predictions before labels, and compare against both the prior expert and coverage forest. Keep pooled/subgroup MAE, both error tails, and cap32/64/128 false acceptances/rejections in the gate. No threshold selection on that fresh panel.

Reproduce: `.venv/bin/python research/agent/reverse_regime_model.py`. All source hashes, coefficients and replay predictions are in `development.json`. No production model changed.
