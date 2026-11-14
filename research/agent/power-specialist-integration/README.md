# Scoped specialist inference integration

`power_specialist_inference.apply_specialist(baseline, formula)` applies the exact model as an explicit research wrapper. It verifies the model artifact hash, preserves baseline abstentions and returns the original response outside the specialist domain. Production defaults remain unchanged.

| Behavior | Contract |
|---|---|
| Caller budget | Preserved; comparison uses the supplied positive integer cap |
| Scope | Recorded constants and shift range; other formulas fall back |
| Shift0/1 extrapolation | Disabled by default; explicit boolean opt-in required |
| Unsupported baseline | Remains unresolved, even with extrapolation enabled |
| Certification | Always false for specialist estimates |
| Numerical output | Exact integer arithmetic; no tolerance or rounding |

Example in `example.json`: shift3 with constant−2^31 yields86 packed cells and is estimated within cap86. The response names its scope and validation evidence. The evidence supports narrow same-family interpolation under the recorded synthesis flow, not arbitrary source/toolchain variants or verified hardware fit.

Five tests replay all16 frozen validation predictions, exercise caller caps85/86/87, verify no input mutation, preserve abstentions/fallback, enforce extrapolation opt-in and reject inconsistent baseline contracts. This is an inference component for the research pipeline, not automatic production promotion or evidence that a language model can choose its domain safely.
