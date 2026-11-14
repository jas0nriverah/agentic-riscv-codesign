# Local proposal-generation trial

Two greedy generations from the cached Qwen2.5 0.5B four-bit checkpoint; one retrospective review packet, 1,024 output tokens maximum per arm, no fits or hardware measurements. Protocol committed at `cd6811e8`; inference-only import fix at `f0d0ea94` preceded generation. The first launch failed on an unused preparation dependency before loading the model; moving that import into preparation fixed it.

| Output task | Strict valid | Generation time | Observed failure |
|---|---:|---:|---|
| Write complete evidence contract | 0/1 | 3.56 s | Markdown fences and copied evidence instead of a proposal |
| Controller owns evidence; model writes three decision fields | 0/1 | 0.46 s | Markdown fences |

A separate, post-hoc fence-removal diagnostic still rejects the full-contract output (schema mismatch). The controller-scaffold output then passes the structural contract, but its hypothesis only says “add training evidence to prelut-router-validation dataset.” It gives no causal explanation, feature/coverage target, or specific intervention. This is **not a scientifically adequate plan**, despite structurally valid fields. No experiment was executed or model promoted.

## Decision

Keep verified evidence, denominators, coverage and budgets under controller control. Evaluate hypothesis quality separately from syntax. The next generator contract should request a specific training-pattern change and a falsifiable expected effect, tied to cited regressions; a valid JSON wrapper alone cannot establish those properties. The two tasks have different output lengths and only one attempt each, so this trial does not estimate general planning accuracy or establish a timing advantage.

`protocol.json` contains exact prompts and reviewed evidence; `outcome.json` retains both unmodified outputs, weights hash and timings. `fence-diagnostic.json` is explicitly post-hoc and does not alter strict scores. The validator and controller boundary passed 21 targeted tests.

Replay (cached model and MLX environment required): inspect the retained prompts and use a new output directory; the runner deliberately refuses to overwrite the outcome. No automatic model download or experiment execution is enabled.
