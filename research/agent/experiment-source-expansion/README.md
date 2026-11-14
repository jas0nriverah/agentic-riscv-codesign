# Bounded experiment-report attachment

`--retrieval hybrid_reports` is an experimental agent mode that attaches the first two distinct experiment README sources found in the top six search hits. It skips overview pages, follows no links, and adds at most8,000 characters per report and16,000 in total. The default remains nested hybrid search with explicit candidate-linked evidence.

| New authored questions (4) | Complete /4 | Required facts /16 | Added characters, total |
|---|---:|---:|---:|
| Search only | 0 | 4 | 0 |
| Source + links | 2 | 8 | 32,575 |
| Experiment sources only | 2 | 8 | 16,575 |

| Consumed development questions (12) | Complete /12 | Required facts /48 | Added characters, total |
|---|---:|---:|---:|
| Search only | 6 | 32 | 0 |
| Source + links | 8 | 34 | 109,054 |
| Experiment sources only | 7 | 33 | 65,825 |

The new option improves fact completeness over search alone with less added text than source-plus-links, but loses one recovered historical fact relative to that comparator. It is not a universal winner. Two of four new questions remain incomplete. A source-selection policy cannot guarantee that the right report ranks among its first two eligible documents.

## Evaluation scope

Queries and rubrics were fixed at `341609a1` before scoring against corpus revision `5c403a71`. All rubrics pass satisfiability checks against the complete indexed corpus. The four new questions are authored development questions; the other twelve are explicitly reused. Facts count as literal phrases within specified relevant sources. This does not measure entailment, answer correctness, independent human relevance judgments or downstream ML accuracy.

Both expansion comparators share a two-report/16,000-character maximum; the experiment-only option additionally caps each report at8,000 characters. Complete passages, attachments and missing facts are retained in `outcome.json`. No LLM calls, hardware measurements or model fits occurred.

Nineteen focused tests pass, including overview exclusion, deduplication, per-report/global bounds, unknown-path rejection, zero budgets, opt-in invocation and preservation of deterministic review authority. Added report text remains context only and cannot authorize execution or promotion.

Example: `.venv/bin/python research/agent/evidence_agent.py 'What supports the addition improvement?' --candidate addition_pipeline --retrieval hybrid_reports`.
