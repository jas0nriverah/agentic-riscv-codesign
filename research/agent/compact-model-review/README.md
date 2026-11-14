# Compact model-review prompts

`evidence_agent.py --candidate model_followups --compact-review` retains all68 regression records exactly, reducing the serialized review from258,363 to24,335 bytes (90.6%). The full813-record review remains the default. This measures JSON bytes, not tokens, inference cost or LLM quality.

The projection preserves decisions, explicit evidence IDs, values, sources, denominators and the consumed-data scope of every regression. It records how many nonregressions were omitted per experiment and hashes the full canonical evidence list. It rejects missing regression flags, duplicate IDs and disagreement with the authoritative regression index. Linked reports are collected before compaction so their source coverage is preserved.

Improved and unchanged metric values are intentionally omitted in compact mode. Use the full review when assessing numerical tradeoffs; the compact prompt is for planning against known failures. No claim that omitted metrics are equivalent, that retained records are statistically independent, or that compaction improves reasoning quality is made.

Five targeted tests passed. An actual CLI response was compared against the full pinned review: every retained regression is identical, and decision/execution authority is unchanged. `audit.json` records the size comparison. This option is restricted to the model-followup schema; other candidate schemas require their own omission rules.
