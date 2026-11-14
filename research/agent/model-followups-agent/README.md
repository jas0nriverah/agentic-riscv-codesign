# Model-followup review in the evidence agent

The agent now accepts `--candidate model_followups`. It recomputes every stored subgroup score for the bit-feature, uniform-ensemble and mapped-decomposition experiments against the current residual predictor. It also recounts the repeated boundary budget failure from all three paired seeds.

| Candidate | Review |
|---|---|
| Bit descriptors | Reject: average/tail regressions and repeated new false acceptances |
| Uniform count-model ensemble | Reject: subgroup and tail regressions remain |
| Mapped-resource decomposition | Reject: subgroup and tail regressions remain |

The answer is pinned to repository revisioncdb35054, includes citation-addressable metrics with denominators, and links all four relevant experiment reports. Search context cannot change the deterministic review decision. A passing artifact test is explicitly distinguished from a passing model gate. No execution or promotion is allowed.

`answer.json` records an actual CLI query asking whether to promote these candidates. This is structured evidence retrieval and deterministic numerical review, not free-form LLM reasoning or a general agent-quality benchmark. Two tests verify recomputed failures, paired-seed values, explicit revision routing and denied execution. No model fits or measurements.

Run: `python research/agent/evidence_agent.py 'Which model followups failed and why?' --candidate model_followups`.
