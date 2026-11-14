# Training support for actual application candidates

Recent comparator augmentation mostly misses the structure distribution extracted from applications. This inventory guides acquisition toward real candidate patterns, without treating structural support as proof of prediction quality.

| Full max4-operation pool | Candidates | No baseline structure support | No refined structure support |
|---|---:|---:|---:|
| QOI | 70 | 31 | 30 |
| jsmn | 22 | 8 | 8 |
| heatshrink decoder | 24 | 11 | 11 |

Counts mask integer constants, sort children for commutative operators, and allow consistent input renaming. They preserve input sharing and noncommutative operand direction. Without that normalization, unsupported counts are32/8/11 for both models. Baseline1937 and comparator refinement1969 are audited by exact formula counts and source hashes. Thirty-two added comparator rows close only one normalized structural gap among these application pools.

Two unsupported patterns recur in QOI and heatshrink: `slli(add(in0,in1),k)` and `or(sltiu(in0,k),in1)`. Their presence across two applications makes them candidates for bounded coverage acquisition. It does not establish that either currently predicts poorly. Recorded QOI/jsmn measurements and original-control predictions are attached where available; heatshrink remains unmeasured. Ranking uses application count, distinct formula count and lexical order, never predicted gains.

`normalized-outcome.json` retains every application formula, both support counts, normalization keys and available consumed errors. `outcome.json` retains the initial order-sensitive diagnostic. The script now emits the normalized version, which also contains all order-sensitive counts. Three tests check constant masking, commutative/input normalization and preserved sharing/direction.

Constants can drastically change mapped cost even within one shape. Structural absence is only an acquisition signal, not a learned uncertainty score, semantic-equivalence proof or certified out-of-distribution detector. These application pools are already consumed; fitting to their patterns requires fresh application or composition validation. No fits, new labels or model promotion occurred.

Next: measure the unlabelled heatshrink sample against the frozen baseline and evaluate application-relevant training coverage with prediction-before-label validation, preserving original and budget endpoints. Avoid spending the next budget on more specialist patterns absent from applications.
