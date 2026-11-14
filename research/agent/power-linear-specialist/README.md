# Scoped shift-linear model: promising fit, numerical budget failure

A line fitted to16 measured power-constant training circuits reduces consumed boundary MAE1.8614→0.5419 by changing only the two largest underpredictions. The other100 evaluation circuits remain unchanged. All standard32/64/128 checks pass, **but the exhaustive integer-cap audit finds new false rejections at caps92 and95**. No promotion.

The cause is explicit: least squares returns predictions92.00000000000003 and95.00000000000003 for targets92 and95. Strict budget comparisons correctly treat those values as above the cap. The narrow cap grid would miss this failure. `integer-cap-audit.json` records the1..2048 sensitivity check.

Plan2966c39c fixes one ordinary least-squares fit on shift, using only the new16 training labels. Applicability is the existing exact addition syntax, either signed constant present in that training corpus, and shift0 through its maximum observed shift29. Shifts0/1 are below the measured minimum2 and are explicitly flagged as extrapolation. Both changed evaluation cases are extrapolations. The older high-shift cases and unsupported baseline cases are preserved.

This is a post-hoc scoped model hypothesis, not a universal synthesis law or independent validation. Exact fit on training data does not validate the unmeasured shift range. One descriptor test covers commuted domain eligibility, boundaries, extrapolation and unrelated/same-input rejection. No synthesis or forest fits were added.

Next: if the integer training data truly satisfy an exact affine relation, derive and verify it using rational arithmetic rather than introduce an arbitrary budget tolerance. Freeze that representation before a fresh, same-family validation cohort. Such validation would still not establish broad application transfer.
