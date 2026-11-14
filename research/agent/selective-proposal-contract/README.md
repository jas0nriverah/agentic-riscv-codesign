# Scope-preserving experiment proposals

The proposal validator now requires selective-model proposals to copy the reviewed reference model, metric denominator and generalization scope alongside each cited value. It also requires exact coverage counts and commitments to common-predicted-case comparison plus abstention/measurement-cost reporting.

Previously, a valid metric citation did not bind these comparison details. A proposal could omit the fact that its MAE covered only12 predictions rather than16 circuits. The revised contract rejects that omission instead of treating a copied number as sufficient grounding.

Twenty tests pass across selective proposals, legacy comparator proposals and routed-model review. Mutations cover changed denominators/references, synthetic-to-application scope upgrades, converting abstentions to predictions, erasing unresolved cases, boolean/integer substitutions and dropping common-case evaluation. Legacy nonselective proposal behavior remains tested.

`authored-draft.json` is a hand-authored bounded routing hypothesis validated against the pinned review. It is **not** an LLM planning-success result. Validation confirms evidence identity, copied fields and declared compute bounds; it neither proves the hypothesis nor checks every free-form sentence, executes a job or approves promotion. The next empirical step needs a preregistered circuit set and fresh labels.

```sh
.venv/bin/python research/agent/prelut_router_proposal.py
PYTHONPATH=research/agent .venv/bin/python -m unittest \
  research/agent/test_selective_experiment_contract.py \
  research/agent/test_experiment_contract.py \
  research/agent/test_review_prelut_router.py
```
