# Verified mapped-resource training targets

Recovered auxiliary targets for all112 existing training circuits without new synthesis. Each formula's generated RTL matches its archived source; packed cell totals are independently recounted and match the existing training label. Row order exactly matches the current model's training manifest. All seven evaluation panels and the reserved16 circuits are excluded.

| Packed cells minus mapped LUT4 | Training circuits |
|---|---:|
| 2 | 52 |
| 3 | 53 |
| 4 | 7 |

Each row retains the eight pre-mapping semantic input features, mapped LUT4/carry targets, packed-cell target, archive paths, member indices and individual netlist hashes. Whole-source hashes are also recorded. Stage names reflect historical archive naming; these112 rows are already the current training corpus, including older data previously called `test`. No current evaluation rows were added.

Mapped counts and packing increments are **training targets only**. Supplying actual mapped counts at evaluation would leak synthesis work and misrepresent a pre-synthesis predictor. Carry counts must not be added blindly to LUT counts because packing can share cells.

Next bounded experiment: keep the existing positive linear base; train one residual forest for mapped LUT count minus that base and a second forest for packing increment, both using only the eight pre-mapping inputs. Sum their predictions with the base. Use identical fixed forest settings and support/routing, compare against the existing one-residual model on all subgroup/tail/budget endpoints, and retain negative results. This is a target decomposition ablation, not a claimed physical law. If promising, require paired-seed confirmation before fresh validation.

Two artifact tests verify training identity, additive target reconstruction and evaluation/reserved exclusions. No new model fit, independent accuracy claim or promotion occurred in this preparation step.
