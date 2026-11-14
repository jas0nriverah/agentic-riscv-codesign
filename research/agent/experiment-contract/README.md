# Evidence-bound experiment proposals

The proposal contract requires every reviewed regression, exact copied metric observations, a pinned review hash, bounded compute and declared fresh-validation rules. It rejects missing failures, invented numbers, stale review identity, unknown actions, invalid budgets and weakened validation commitments.

| Check | Required |
|---|---|
| Evidence | Every regression ID; metric and both values match the review |
| Identity | Candidate, resolved revision, canonical review SHA256 |
| Compute | ≤2 fits,≤16 training labels,16 validation labels, one worker |
| Validation | Predictions frozen before labels; test excluded from training; all subgroup, aggregate, tail and cap-error endpoints no worse |
| Reporting | Retain negative results; no independent-application claim from the synthetic test |
| Authority | Valid proposal never grants execution or model promotion |

`comparator_proposal.py` produces an **authored**, machine-validated draft for transformed-input comparator coverage. It is not an LLM-generated success. Its hypothesis remains unverified and its circuits still require preregistration before any job can run. No compute is launched. `comparator-next-proposal.json` retains the draft and validation result.

The earlier local planner schema admitted one citation and did not require the complete failure set. This contract is an additional candidate-independent validation component, not a claim that a language model now reliably proposes useful experiments. Future generated drafts must pass it, then receive separately audited circuit selection and evaluation. Schema validation cannot prove free-text hypotheses or enforce future execution behavior by itself.

Eleven focused tests cover the contract and the comparator review. The bound is deliberate for this research loop; other experiment sizes require an explicit revised contract rather than silently exceeding it.
