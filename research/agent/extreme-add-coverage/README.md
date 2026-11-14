# Extreme-constant training coverage

Sixteen new circuits were measured **for training only**, not validation. Four constants near signed32-bit limits are paired with unshifted and shift2/29/31 commuted additions. A separate set of16 constants/shift3/28/30 formulas is reserved and remains unmeasured.

Protocol frozen at `238563de`, original-model responses and feature archives at `5cbe0d1a` before labels. Sixteen partial extractions,16 full synthesis/pack measurements,one worker,zero fits during measurement and5,696 sampled RTL comparisons. Archive checks verify packed counts, netlist/log agreement, feature reconstruction, RTL identity and exact baseline replay.

`audit.json` describes the old models on these new training rows; it is not validation of the subsequently fitted112-row model. That model's consumed-panel comparison is in [extreme-add-model](../extreme-add-model/README.md). Its strict gate failed, so no reserved validation labels were spent.
