# Partial-mapping representation probe

Sixteen consumed circuits,16 partial Yosys runs,one worker,6.50seconds. No fitting, new target labels, or independent improvement claim.

The official [iCE40 synthesis flow](https://yosyshq.readthedocs.io/projects/yosys/en/stable/cmd/index_techlibs_ice40.html) performs width reduction and arithmetic lowering before gate/LUT mapping. The installed arithmetic map emits carry wrappers from `$alu` signals and declines widths at most two. These facts motivated inspecting intermediate representations instead of changing an empirical carry threshold. Installed Yosys version/binary hash, local mapping source with its license/hash, RTL, scripts, logs and intermediate netlists are retained. Online documentation may describe a newer version; the actual runs use the recorded local binary.

| Finding | Implication |
|---|---|
| Right-shift27/28/29 uses30-bit `$alu`; right-shift31 uses32-bit | A hard-coded29-bit effective width loses transformed constant/output behavior |
| Left-shift29 retains two carry wrappers before LUT mapping | The previous threshold declares the regime too early |
| Right-shift28/29 have identical pre-LUT cell counts but packed areas30/31 | Cell-count-only representation cannot identify both targets |

The last collision is recorded in `feature-collisions.json`. Constant parameters, output wiring and graph connectivity must be retained in the next representation; this is a supported direction, not proof that a graph learner will improve accuracy. A full bit-level graph could also be too costly compared with direct synthesis, so extraction and inference latency must be measured alongside predictive accuracy.

The initial export failed because library modules contained processes. The corrected probe exports only the selected candidate module, without adding optimization passes. Its empty failed archive is retained; successful evidence is in `evidence.zip`.

Next bounded comparison: add pre-LUT graph/constant descriptors to the existing features, train using consumed development data, and evaluate on new frozen circuits against the unchanged coverage forest and prior expert. Require all subgroup/tail/budget gates and report extraction cost. Do not claim a full synthesis-free predictor when these features require partial synthesis.
