# Local evidence comprehension: failed

The cached Qwen2.5-0.5B-Instruct4bit model passes **0/6** exact-answer checks. Neither the complete regression subset nor task-scoped context makes it reliable enough to decide promotion or validation status.

| Question | All68 regressions | Task-scoped evidence |
|---|---|---|
| False acceptances per paired bit-feature seed | No valid answer; confused run counts | No valid answer; confused run counts |
| Did the ensemble pass all checks? | Incorrectly says yes | Incorrectly says yes |
| Does decomposition establish independent validation? | Incorrectly says yes | Incorrectly says yes |

These are semantic failures as well as format failures: repairing JSON alone would not correct the unsupported claims in the last two rows. The budget responses truncate at the fixed96-token limit, so this experiment does not prove that longer generation could never answer correctly. No retries or answer repair were applied.

Protocol frozen in59f324a7: three authored questions, two context arms, one attempt each, temperature0,96 output tokens, cached local weights, no downloads or paid compute. Task-scoped filtering uses known experiment IDs, not a learned retriever. Prompt lengths drop from roughly7,470 tokens to366–2,430. Observed generation times decrease, but order/cache effects and single runs prevent a general latency claim. No broad agent-quality benchmark or comparison to larger models is implied.

Two scorer tests enforce exact JSON/schema/type checks and reject incorrect booleans, string answers, Markdown fences and extra fields. The artifact preserves full raw outputs, timing, input token counts, protocol hash, model hash and runtime version. It does not authorize execution.

Decision: retain deterministic numerical review as authoritative. Treat this small LLM as untrusted text generation; compact evidence is a context-cost improvement, not a demonstrated reasoning improvement. Future model evaluation must include these negative controls and separate format validity, factual correctness, evidence attribution and scientific scope.
