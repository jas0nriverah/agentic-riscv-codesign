# Full shift-offset cost map

Measure `sll(in0,addi(in1,k))` for every residue k=0…31 under the same toolchain. This is a complete diagnostic for one expression shape, not independent application evaluation.

![Measured cost by effective offset](mapping-cost.svg)

| Offset class | Packed cells |
|---|---:|
| Odd | 163 |
| 2 modulo4 | 161 |
| 4 modulo8 | 179 |
| 8 or24 | 160 |
| 0 | 159 |
| 16 | 169 |

The fitted examples for this exact shape cover residues31,21,24,2 and miss the high-cost 4-modulo8 class containing jsmn's −92 offset. All 32 residues have distinct selected 217-feature vectors. Thus feature collisions do not force the shared error; this supports testing targeted coverage, not a claim that the current forest will learn the pattern automatically. The cost map is specific to this fixed synthesis/packing flow, not a general hardware law.

All 32 circuits passed 11,392 sampled RTL comparisons. Netlist and utilization-log packed counts agree. Thirty-two single-worker target syntheses/pack jobs plus feature extraction; zero model fits. The original four historical labels were separately reproduced, and four equivalent representatives of residue4 were separately checked. [Raw measurements](outcome.json), [feature/provenance audit](audit.json), [PDF figure](mapping-cost.pdf). `render_shift_map.py` regenerates the figure from the recorded labels.

All 32 classes are now consumed development measurements. A next coverage model may train on them, but cannot call another representative of the same class independent validation. It should be tested on new operand compositions or a new application source while retaining the existing application and hardware-budget regressions as descriptive checks. No model promotion or accuracy improvement is claimed by this diagnostic.
