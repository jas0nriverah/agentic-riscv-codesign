# An experiment agent for ISAForge

The engineering question is whether access to past failures helps an agent choose training circuits that improve area prediction while preserving budget decisions. This directory implements and evaluates the retrieval stage. The proposed generator, experiment controller and prospective predictor comparison below are subsequent experiments.

## What the literature contributes

| Primary study | Finding or method | ISAForge design implication |
| --- | --- | --- |
| [Lewis et al., RAG](https://arxiv.org/abs/2005.11401) | A generator conditions answers on passages retrieved from external memory. | Retrieve an experiment passage, attach its revision and line, and require a hypothesis to identify the observation that motivates it. |
| [Reimers and Gurevych, Sentence-BERT](https://arxiv.org/abs/1908.10084) | Independent sentence embeddings make cosine similarity search practical. | Cache report embeddings once per corpus revision. Compare paraphrase retrieval against the local latent-semantic baseline before paying the additional inference cost. |
| [Thakur et al., BEIR](https://arxiv.org/abs/2104.08663) | Across 18 datasets BM25 remained competitive. Reranking improved average effectiveness at higher cost. | Keep a lexical control. Benchmark retrieval by query type, including exact cap values, formula syntax and paraphrased failure descriptions. |
| [Yao et al., ReAct](https://arxiv.org/abs/2210.03629) | An agent interleaves actions with observations from tools. | Require a tool result after each acquisition, inference or scoring action. Store the observation alongside the proposal that triggered it. |
| [AIDE](https://arxiv.org/abs/2502.13138) | ML engineering can be formulated as search over candidate implementations. | Represent each experiment as a child of a frozen baseline. Under the existing compute limit, try one intervention per comparison and retain failed children. |
| [Chan et al., MLE-bench](https://arxiv.org/abs/2410.07095) | The benchmark evaluates ML agents on 75 competitions and investigates resource scaling and contamination. | Score the completed experimental artifact under equal resource limits. Keep future evaluation labels outside the agent's retrieval corpus. |
| [Es et al., Ragas](https://arxiv.org/abs/2309.15217) | Retrieval relevance, answer relevance and faithful use of context can be evaluated separately. | Grade passage selection before testing a generator. A plausible proposal can still cite the wrong experiment. |
| [Min et al., FActScore](https://arxiv.org/abs/2305.14251) | Generated statements can be decomposed into facts and checked against sources. | Break a proposal into claims about circuit count, target, cohort, comparator and direction of effect. Verify numerical claims against structured receipts. |

These are transfers of methods to FPGA research. The papers evaluate other tasks. ISAForge needs its own evidence for retrieval quality, experiment quality and circuit prediction.

## Runnable retrieval comparison

From a normal repository checkout with the research environment installed, run the following commands. Shallow clones need the revision named in the script available locally.

```sh
.venv/bin/python research/agent/retrieve.py --evaluate
.venv/bin/python research/agent/retrieve.py --method hybrid "Why did sharing coverage create unsafe budget decisions?"
```

The corpus consists of completed experiment README files from a single Git revision. Each passage records its report, line and heading. Search returns up to three distinct reports so that repeated paragraphs in one experiment cannot occupy the whole context. The prototype compares TF-IDF cosine similarity, 32-dimensional latent semantic analysis and an equal-weight combination. Latent semantic analysis learns term co-occurrence from this small corpus. A pretrained sentence encoder would introduce an external model and needs a separate comparison.

| Development metric on eight authored questions | Lexical | Latent | Hybrid |
| --- | ---: | ---: | ---: |
| Intended report in top three | 6/8 | 7/8 | 7/8 |
| Mean reciprocal rank through three | 0.688 | 0.729 | 0.750 |

All three missed the question about directly learning hardware feasibility. The hybrid also moved the synthesis-timeout question from first to second. There is one author-assigned relevant report per question, although related reports may contain valid evidence. A report hit also gives no guarantee that the selected paragraph supports the answer. These are development measurements. Select a production retriever using new questions, passage-level judgments, multiple acceptable citations and unanswerable prompts. Record the fixed query set before trying BM25, pretrained dense retrieval or a reranker. Compare cold index cost, warm latency, retrieval quality and failures at the same context length.

## Grounded proposal generation

Give the generator the research question, resource envelope and passages with stable citations. Request structured fields for baseline commit, observed failure, supporting passages, counterevidence, hypothesized mechanism, a single planned change, predicted direction by subgroup, and a falsifying result. If support is insufficient, return the missing observation. Parse this response against a schema. Resolve every citation against the pinned corpus and check numerical claims using the corresponding JSON record. Human review can grade causal reasoning where the record supports several hypotheses.

The first candidate question concerns circuits around 128 LUT4. The previous experiment acquired 32 training labels, yet the two new descriptor matches for three unsafe targets both measured within budget. A grounded proposal should cite that specific finding and the four newly introduced false acceptances. It could then request paired control/sharing variants with measured examples on both sides of the cap. Similarity between report passages or formulas alone cannot supply an area label. [Measured evidence](../../results/control-sharing-coverage/README.md)

## Experiment loop

1. Retrieve prior attempts, failures and counterexamples from material available before the proposed run. Freeze the index revision and write the returned passages to the run record.
2. Generate one testable proposal. Check which earlier intervention it differs from, the hypothesized benefit and the hardware decisions that might regress.
3. Freeze protocol, candidate generator, family-disjoint split, point-estimate comparator, metrics, maximum fits and synthesis budget. Forecast the complete mandatory cohort from observed worker timings.
4. Acquire training evidence within that budget. For the paired-coverage hypothesis, require feasible and infeasible examples in the specified structural bins before fitting. Missing support is an acquisition result.
5. Fit on eligible training data, evaluate retained development gates and freeze candidate predictions. A separate evaluator owns fresh labels. It joins them only after the prediction freeze.
6. Record each result and stop reason, including timeouts. Add the final report to the corpus for future iterations. Repeated agent trials use independent experiment families and the same compute allowance.

A controller can implement these as explicit states with a run ID, parent commit, input hashes, resumable receipts, remaining worker-seconds and a terminal decision. Replaying a completed stage should return the recorded result. The model proposes experiments. The controller counts jobs and enforces the protocol. The evaluator computes metrics from artifacts.

## How to test whether the agent improves the predictor

Use the same generator, prompts, temperature, tools, tokens, family split and synthesis allocation in three arms: no retrieved context, lexical context, and semantic/hybrid context. Pair runs by task and seed. Keep retrieved context lengths matched. Lock the arms and scoring rules before accessing new task outcomes. Start with historical time-sliced replay to test whether each arm can recover past failure evidence using only records available at the cutoff. Reserve new circuit families for a subsequent prospective trial.

| Layer | Outcomes to record |
| --- | --- |
| Retrieval | Passage recall@3, reciprocal rank, latency, citation validity and correct abstention on unanswerable questions |
| Proposal | Fraction of atomic empirical claims supported, numerical agreement with receipts, duplicate trials, feasible compute forecast and independently judged falsifiability |
| Execution | Completed mandatory cohorts, valid artifacts, fits, summed worker time, retries and protocol deviations |
| Predictor | Paired family-macro MAE, positive-target MAPE with denominator, worst underprediction, false accepts and rejects by cap and subgroup |
| Decision | New cases harmed versus incumbent, repaired cases, eligibility under frozen gates and independent replay |

Evaluate incomplete runs as incomplete in the agent completion denominator. For predictor outcomes require complete cohorts. Report per-family scores and paired differences before pooling. If enough independent families are available, quantify uncertainty by resampling families. An agent earns a performance claim when it increases the rate of independently validated predictor improvements at the same compute budget. This trial has measured only the first layer.

## Boundary acquisition replay

Run `.venv/bin/python research/agent/boundary_proposal.py` to compile the first structured proposal and its budget decision. This deterministic task-specific compiler uses a targeted follow-up query, retrieves the cost table, checks its values against the pinned JSON diagnostics and derives estimates from completed worker timings. The archived [proposal](boundary-proposal.json) contains the source revision, passage and rejection criteria. The intervention and query were authored with prior knowledge of the failures. This replay measures engineering feasibility. A blinded comparison of generated proposals is still pending.

Table retrieval is optional. On the original eight development questions, adding table rows reduced hybrid hit@3 from 7/8 to 6/8 and MRR@3 from 0.750 to 0.500. For the targeted profile question it retrieved the relevant table row first. Use `retrieve.py --tables --evaluate` to reproduce the aggregate result.

Repeating the previous phase sizes and extrapolating 16 completed fresh-label worker durations to 55 labels gives 378 worker-seconds using the median or 533 using the mean. Both exceed the 300-second limit. These are planning scenarios from the first general cases. Missing later templates could change the estimates. Profiling measurement overhead on already measured circuits is a concrete next experiment before a new acquisition trial.

## Measurement cost audit

The archive contains both Yosys end-of-script times for every completed label. Reconcile these against elapsed worker time with `.venv/bin/python research/agent/profile_measurement.py`. The replay authenticates each archive against the pinned Git manifest. The residual includes all time outside the two rounded tool-reported intervals. It has no independent attribution to individual operations.

| Completed labels | Worker seconds | Generic Yosys | iCE40 Yosys | Residual |
| --- | ---: | ---: | ---: | ---: |
| Training, 32 | 43.64 | 3.68 | 16.30 | 23.66 |
| Fresh, first 16 | 102.60 | 6.75 | 24.65 | 71.20 |

Eliminating the entire fresh-label residual would put the earlier mean forecast at 287.96 worker-seconds, with just 12.04 seconds below the cap. This optimistic scenario assumes that the missing circuits have comparable synthesis costs. Partial savings alone could still exceed the budget. [Per-circuit timings](measurement-profile.json)

A serial warm-process replay of the first and last completed fresh circuits reproduced their RTL hashes, synthesis tool versions, generic cell types and depth, and mapped cell types. The synthesis calls took 0.66 and 0.86 seconds on this host. The original protocol validation and point-freeze checks together took 0.045 seconds in the replay. This measurement gives little reason to remove those checks. A matched cold-worker versus persistent-worker comparison across template families is needed to identify how much time can reliably be saved. Run `.venv/bin/python research/agent/time_known_labels.py` on the recorded native toolchain to repeat the diagnostic. [Component timings](known-label-profile.json)

## Paired execution and predictor trials

The serial scheduling replay selected the first available completed case from each of four general templates. Both schedules repeated the archive digest, protocol, point freeze and output comparisons for every circuit. The fresh schedule created a Python process per circuit. The reused schedule ran four circuits per process. Across forward and reverse orders, fresh batches took 5.37 and 5.02 seconds versus 3.24 and 3.27 seconds for reused batches. These timings include imports and child exit. The serial replay covers four known formulas and excludes new RTL verification, training and feature extraction. The full-cohort cost forecast still needs measurements for the other template populations. [Execution record](worker-comparison.json)

A second experiment tested whether circuit-level retrieval could improve actual point estimates. Within each existing grouped fold, the candidate retrieved five training rows by Euclidean distance on 336 log-transformed descriptors standardized using training data. It gave their median measured area 20% weight and the frozen out-of-fold base estimate 80%. The candidate clipped the blend to the incumbent's decision interval at 32, 64 and 128 LUT4. The neighbor count and weight are engineering choices tested once. These folds contain previously studied development data.

Across 1,665 circuits and 522 groups, group-macro MAE rose from 10.57 to 18.74 LUT4, positive-target MAPE rose from 24.32% to 33.99%, and worst underprediction rose from 190.40 to 383.33 LUT4. Clipping preserved every cap decision by construction. Reject this blend. A subsequent diagnostic should inspect which retrieved neighbors disagree on mapped area within costly groups before proposing another estimator. Reproduce with `.venv/bin/python research/agent/circuit_neighbors.py`. [Predictor comparison](circuit-neighbors.json)

### Structural size and retrieval support

On the same development folds, scale each neighbor's measured area by the ratio of query to neighbor greedy LUT4 cover, adding one to both cover counts to handle zero. Keep five neighbors, the 20% blend and the same budget clipping. This isolated change lowers group-macro MAE from 18.741 for raw retrieval to 10.626 LUT4. The incumbent scores 10.568. Positive-target MAPE rises from the incumbent's 24.32% to 26.56%. Worst underprediction falls from 190.40 to 188.32 LUT4. The blend improves 658 circuits and worsens 695. Reject the revision on the primary endpoint. [Full results and five counterexamples](size-adjusted-neighbors.json)

The most harmed circuit computes the signed high half of a multiply followed by an arithmetic shift. Its measured cost is 3,012 LUT4. Its five neighbors include masked multiplies ranging from 581 to 3,008 LUT4. Cover scaling still pushes the incumbent estimate down by 46.79 LUT4. This observation motivated a follow-up requiring the same operator tree and operand order while ignoring immediate values. Across the held-out groups, zero rows have five qualifying training neighbors. The policy falls back on every circuit. Any future retrieval policy needs to report how often it actually changes a prediction. [Coverage replay](topology-neighbors.json)

Replay the comparisons with `.venv/bin/python research/agent/circuit_neighbors.py --size-adjusted` and `--matched-topology`. Both are retrospective development comparisons. The topology rule was chosen after inspecting size-adjusted errors.

### Matching multiply operands by width

A single multiply provides a compact retrieval key from its opcode and the two interpreted operand widths. The widths come from the existing known-bit analyzer. The key treats operand order as significant for mixed signed/unsigned multiplication. Other operations surrounding the multiply may differ. Five training neighbors, cover normalization, blend weight and cap clipping carry over from the previous comparison.

Of 186 single-multiply development rows, 76 had sufficient training support and changed prediction across 60 groups. Accuracy improved on 49 rows and regressed on 27. Group-macro MAE fell from 10.568 to 10.172 LUT4, while worst underprediction rose from 190.40 to 213.48 LUT4. Budget decisions matched at all three caps by construction. [Development comparison](width-neighbors.json)

| Published panel | Changed predictions | Pooled MAE, base → width |
| --- | ---: | ---: |
| Research baselines | 16/192 | 32.161 → 32.702 |
| Application transfer | 2/327 | 0.8330 → 0.8279 |
| Arithmetic stress | 0/32 | 15.521 → 15.521 |

The transfer replay aligns the 336 cached columns by name because the panel and development exports order them differently. The application statistic above weights unique circuits equally. The published family-weighted endpoint has a different interpretation. These historical panels provide retrospective checks. The development tail regression and the research-panel MAE regression preclude promotion. [Transfer replay](width-transfer.json)

Run `.venv/bin/python research/agent/circuit_neighbors.py --matched-width` and `.venv/bin/python research/agent/check_width_transfer.py` to reproduce both evaluations.

### Reading new evidence at a Git cutoff

Run `.venv/bin/python research/agent/review_proposal.py` to replay the width-candidate review. At the pre-experiment revision, the same question returns insufficient candidate evidence. At the post-experiment revision, hybrid retrieval ranks the width study first. The highest-scoring passage describes the two improved application predictions. Reading that passage alone misses the adverse outcomes. The reviewer expands the winning section, follows its structured numerical receipts and reports each before/after comparison with a source and line. It rejects the candidate for the development underprediction regression and synthetic-panel MAE regression. The [review record](width-review.json) includes the original hits and all four scope-specific verdicts.

This deterministic reviewer handles the experimental neighbor comparison schemas. The query was authored after the trial. A topically related section could be selected for an unfamiliar candidate, so the next evaluation should include ambiguous names, named alternatives and absent candidates with independent relevance judgments. The original eight-query retrieval benchmark continues to use its historical corpus.

### Candidate attribution and abstention

Eight authored development questions test exact source-file attribution. Four name one measured candidate. The other four are ambiguous, request multiple candidates, or name an unsupported method. An empty expected evidence set requires abstention for the single-candidate review operation. The original reviewer returned the exact set on 4/8 questions. Size and topology shared a heading, so either question could receive both experiments' results. The raw-neighbor question returned no evidence.

The revised reviewer maps recognized candidate aliases to their measurement filenames and requires a citation in the report at the requested Git cutoff. Semantic matches remain available as background. Each supported receipt is read once. This resolves all eight development questions and preserves abstention for the width question before its experiment was published. Alias coverage was developed on these cases. Performance on independently phrased queries and new candidate families remains open. Run `.venv/bin/python research/agent/evaluate_reviews.py` to compare the [original outcomes](review-baseline.json) with the [updated outcomes](review-evaluation.json).

### Natural-language challenge and controller identity

The frozen 16-question challenge measured the existing alias reviewer on four groups of equal size. It scored 0/4 on paraphrases outside its vocabulary, 4/4 on known names, 0/4 on questions mentioning a known method while asking about another, and 4/4 on the remaining unsupported or multi-candidate questions. Four eligible questions lost their evidence and four questions received another candidate's evidence. The challenge was written with knowledge of the implementation, then committed before scoring. It is a targeted failure probe. [Questions](review-challenge.json) and [outcomes](review-challenge-results.json)

A controller with a structured candidate ID can pass it directly to the reviewer. For example, run `.venv/bin/python research/agent/review_proposal.py 'Summarize this run' --candidate-id width`. The result identifies the source of the selection, checks citations at the chosen revision and evaluates the two width receipts. This interface addresses controller calls where the experiment identity is known upstream. Free-text evaluation remains 8/16 on the challenge. A future language resolver should be assessed with independently collected questions and an explicit wrong-candidate rate.

### First model-authored proposal replay

The controller can emit a JSON evidence packet with a stable candidate ID, source revision, measured values and citations. Run `.venv/bin/python research/agent/proposal_context.py width` to reproduce the packet. Codex in the active conversation used that packet and prior project context to propose allowing only upward corrections from the width retriever. The [proposal](upward-proposal.json) was committed before replay. This demonstrates a human-inspectable generation boundary. The command emits context for the generator. Autonomous model invocation and blinded arm comparisons remain future work.

On development, 36 predictions changed. Group-macro MAE moved from 10.568 to 10.531 LUT4, worst underprediction from 190.40 to 187.16, and positive-target MAPE from 24.321% to 24.328%. Cap decisions were identical. On the historical synthetic panel, nine changes raised pooled MAE from 32.161 to 32.368. This violated the proposal's fixed criterion. The application and arithmetic panels respectively changed two and zero predictions. The one-sided rule bounds underprediction mechanically and can increase overprediction. No fit or synthesis was required. [Development](upward-development.json) and [transfer](upward-transfer.json)

### Controller replay and planner feedback

Run `.venv/bin/python research/agent/replay_iteration.py` to reproduce the upward-correction iteration from the frozen proposal. The command regenerates its evidence packet, resolves the cited IDs, reruns development and transfer inference, checks both outputs against the committed measurements and applies the declared advancement criteria. The underlying inference replays assert pointwise budget-decision preservation. The controller checks the aggregate development cap counts as well. Its JSON feedback names the failing metric and gives both measured values. This adapter supports the upward-correction experiment. The recorded rejection can serve as input to a subsequent planner. [Decision and feedback](iteration-feedback.json)

### Local language-model planner

The first autonomous generation trial used MLX LM with a 4-bit Qwen2.5 0.5B Instruct checkpoint in an isolated Python environment on Apple Silicon. The generator consumed the previous controller feedback and offered two executable intervention choices plus abstention. A single greedy completion had a 150-token ceiling. The generator and validation rules were committed before inference. Model weights live outside the repository. [Checkpoint revision](https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit/tree/a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3)

The model chose the unanimity intervention but attributed failure to `base_estimate`. The measured failure was `research-baselines/pooled_mae`. The controller rejected the proposal before execution. The raw hypothesis also failed to specify an expected measurable effect of unanimity. The automated validator checks the citation and output fields. Hypothesis quality requires a further evaluation. This trial shows that a syntactically valid response can misstate evidence even when the exact metric appears in the prompt. [First completion and provenance](local-proposal.json)

With the checkpoint downloaded at the recorded revision and the recorded MLX LM version installed, run `HF_HUB_OFFLINE=1 python research/agent/generate_iteration.py /path/to/checkpoint`. The checkpoint occupies about 284 MiB. The default ISAForge environment and startup flow have no MLX dependency.

### Citation selection under evidence reordering

The local Qwen checkpoint received three retrospective packets containing measured errors. Two packets each contained one regression and the third contained three ties. Each packet appeared in three cyclic orders, using either stable IDs or metric paths as row labels. Greedy decoding had a 48-token ceiling and one attempt per prompt. The protocol was committed before execution. The exact-match rule accepts the single correct label or NONE. The two formats differ in token length and semantic information. [Prompts, expected labels and raw responses](citation-trial.json)

| Packet | IDs, exact / 3 | Metric paths, exact / 3 |
| --- | ---: | ---: |
| Development tail regression | 1 | 0 |
| Synthetic-panel MAE regression | 1 | 1 |
| Three unchanged measurements | 3 | 0 |

Short IDs increased exact responses from 1/9 to 5/9. On the two packets containing a regression, IDs succeeded on just 2/6 presentations. Reordering changed the selected row. Only three distinct packets were used, and exact responses measure both numeric judgment and format compliance. Continue computing directional changes directly from receipts before giving the planner a proposal task. Run `HF_HUB_OFFLINE=1 python research/agent/evaluate_citations.py /path/to/checkpoint` in the local MLX environment.

### Constrained action selection

The controller supplied the previously verified failing metric and its two values to the local language model. Three single-token labels represented two bounded repairs and abstention. Each action occupied each label once in three cyclic orders. Before inference we fixed a majority rule and a three-way-split fallback to abstention. The model ranked C first on all three presentations. Each action won once, so the controller stopped before predictor evaluation. A subsequent action-descriptions-only control also chose C each time. Order, letter and final list position are confounded in this probe. One task cannot establish whether evidence improves planning across experiments.

Run `HF_HUB_OFFLINE=1 python research/agent/choose_repair.py /path/to/checkpoint` in the MLX environment. Add `--omit-feedback` for the control. The records preserve prompts, token logits, action orders, votes and the final decision. [With feedback](repair-choice.json) and [without feedback](repair-choice-control.json).

### Crossing answer letters with display positions

For each evidence packet, three cyclic action orders were crossed with three independently rotated letter assignments. This produced nine presentations in which every action occupied every letter/position combination once. The same three actions appeared in all packets. In the descriptions-only control the model chose C six times and the last position five times. With the two-sided width failure it chose C six times and the last position six times. With the upward-only failure it chose C five times and the last position three times. Compared with the corresponding control presentation, the selected action changed on three and four presentations respectively.

Unanimity received four of nine votes on each failure. The remaining votes split between abstention (three) and halving the correction (two). These are deterministic presentation variants of two related problems. They establish sensitivity to the inputs but provide no ground truth for the best action. A useful subsequent comparison is to evaluate each allowed action on identical development folds and panels, then score the planner by the measured consequences of its choices. [Raw scores and action mappings](crossed-choices.json)

### Measured consequences of planner choices

Run `.venv/bin/python research/agent/score_repairs.py` to replay both frozen action definitions against the previous advancement criteria. Unanimity changed 13 development predictions and increased group-macro MAE from 10.5678 to 10.5945 LUT4. Halving each upward correction changed 36 predictions and reduced group-macro MAE to 10.5490, but synthetic-panel pooled MAE rose from 32.1609 to 32.2643. Both preserved circuit budget decisions and failed one advancement gate each. The previous upward-only replay still reproduces exactly.

For each of the two evidence packets, six of nine recorded presentations selected a rejected candidate and three selected abstention. The descriptions-only control selected a rejected candidate five times and abstained four times. These counts describe two related packets and reuse the same action outcomes. Every active choice failed on this menu, which limits its ability to measure discovery of successful repairs. The next planner benchmark needs tasks with both advancing and rejected alternatives. [Action-specific metrics, gates and choice counts](repair-outcomes.json)

### Integer-valued area candidate

Measured LUT4 counts are integers. A preregistered postprocessor rounded each base estimate to its nearest integer, preserving all three cap decisions. On the historical grouped development set, positive-target MAPE fell slightly from 24.321% to 24.279%, while group-macro MAE increased from 10.568 to 10.574 LUT4. Primary MAE also increased on all three previously published panels. Application family-macro MAE moved from 0.5066 to 0.5159, the largest relative regression. The screening rule rejects this intervention. Retain fractional estimates when presenting the default model. Replay with `.venv/bin/python research/agent/integer_candidate.py`. [Protocol](integer-protocol.md) and [measurements](integer-results.json).

### Exact RTL retrieval and application overlap

The training-only cache indexes the SHA256 of generated original RTL and returns a measured cost when its matching training labels agree. It uses only other folds for grouped development queries. Across the three transfer panels it uses the same 1,665 training circuits as the base predictor. Exact RTL identity is a narrow equivalence check. Distinct RTL can implement equivalent logic.

The cache matched 105/327 application circuits (32.1%). All 105 had the same formula as their training match. All their measured costs agreed and the base model already predicted each exactly. The remaining 222 circuits have pooled MAE 1.227 LUT4 versus 0.833 across all 327. The remaining rows may still share circuit structure with training. This diagnostic supplements the original family-weighted endpoint. The cache had zero hits on the 1,665 grouped development queries, 192 synthetic benchmark circuits and 32 arithmetic stress cases. No estimate changed. Replay with `.venv/bin/python research/agent/rtl_cache.py`. [Per-panel results and exact-hit identities](rtl-cache-results.json).

### Tree disagreement as a measurement priority

A frozen diagnostic ranks circuits in each historical panel by standard deviation across the 300 trained trees. In the highest quarter (including ties, excluding zero spread), apply the median tree output and preserve the incumbent decision at each hardware cap. Baseline inference reproduced every published point before evaluation. There were zero fits. [Replay script](tree_disagreement.py)

| Panel | Changed | Base MAE in selected / remaining circuits | Primary MAE, base → candidate |
| --- | ---: | ---: | ---: |
| Synthetic | 48/192 | 100.17 / 9.49 | 32.16 → 35.34 |
| Applications | 82/327 | 3.24 / 0.03 | 0.507 → 0.598 |
| Arithmetic | 8/32 | 28.57 / 11.17 | 15.52 → 12.35 |

Disagreement ranked absolute errors positively within all three panels. The median correction worsened primary error on two panels. The agent can instead test whether synthesizing high-disagreement cases improves error reduction per worker-second at a fixed budget. This experiment used a batch-relative threshold and previously observed panels. Correlation gives neither a calibrated error bound nor causal evidence for active learning. [Results](tree-disagreement.json)

### Equal-label active acquisition

The preceding disagreement diagnostic motivated a retrospective active-learning trial. Rotate the five archived group-disjoint folds through test and acquisition roles. In each rotation use three folds for initial training, one as an acquisition pool, and the remaining fold for evaluation. The two acquisition arms reveal 16 archived labels per rotation using a fixed seeded random sample or the 16 greatest initial tree standard deviations. Each arm refits the original 217-feature forest. Evaluation covers all 1,665 rows once across the rotating test folds. Selection uses no pool labels. This is an equal-label comparison with one random draw per fold. Synthesis cost per acquired circuit is unknown.

| Arm | Group-average MAE | Positive MAPE | Worst underprediction |
| --- | ---: | ---: | ---: |
| Initial training | 11.125 | 26.47% | 210.78 |
| Random acquisition | 10.909 | 24.94% | 197.46 |
| Disagreement acquisition | 11.097 | 26.45% | 203.30 |

Disagreement beat random on group-average MAE in two of five rotations. At cap64 its false accepts/rejects were 22/38 versus random's 26/46. At cap32 they were 24/110 versus 22/108. The results do not support adopting the disagreement-only policy. The run used 15 single-thread forest fits and archived labels. [Reproducible acquisition choices and fold outcomes](acquisition-trial.json)

### Diversity within uncertain acquisition batches

The previous disagreement batches represented 12–16 distinct declared groups per 16 labels. The matched random batches represented 8–16. Repeated group membership alone does not explain disagreement's accuracy loss. To test diversity in continuous feature space, select the highest-disagreement row first, then repeatedly maximize the minimum distance to an already selected row among the 64 highest-disagreement candidates. Distances use 217 log-transformed descriptors scaled on seed training rows. The 64-row shortlist and 16-label budget were fixed before the trial.

The diverse batches lowered group-macro MAE from 11.097 for disagreement alone to 10.940 LUT4. Random acquisition scored 10.909. Diversity beat random in three of five rotations, while its aggregate MAPE and worst underestimate were higher. Against random, cap32 false accepts/rejects changed from 22/108 to 20/107, cap64 from 26/46 to 24/36 and cap128 stayed 13/6. These are aggregate counts. They do not establish casewise preservation. This is a retrospective equal-label comparison with a single random draw per fold. Replay with `.venv/bin/python research/agent/acquisition_trial.py --diversity`. [Selected indices and metrics](diverse-trial.json)

### Random-seed sensitivity and individual budget decisions

Replaying the frozen diverse and original random batches reproduced both full metric records exactly. Two additional prespecified random acquisition seeds produced group-macro MAEs of 11.1770 and 11.1672 LUT4, compared with 10.9094 for the original random draw and 10.9397 for diversity. These seeds vary the acquisition labels on shared folds. They are descriptive repeats.

Compared with the three random draws, diversity fixed/introduced 33/18, 35/15 and 28/30 circuit-budget mistakes respectively. At cap128, diversity made exactly the same decisions as the original random draw but introduced six false accepts versus the last draw. At cap64, diversity lowered both error counts versus every tested draw. These contrasts motivate checking the identities of newly harmed circuits at each budget before adopting an acquisition policy. The recorded event list contains the original formula, measurement, cap, both predictions and error direction. [Replay and case records](acquisition-sensitivity.json)

### Acquisition-policy selection with retrieved reports

A retrospective decision task asks which of two acquisition policies had fewer false accepts at each hardware cap, averaging the uniform-random policy across its three acquisition seeds. Retrieval uses the committed historical report corpus at the acquisition-sensitivity cutoff. The local model receives the question alone or with the top three lexical or hybrid passages. For each cap and method, cross the two action orders with the two answer-label orders. The evaluator resolves each choice against the numerical record. Numeric labels used for scoring are excluded from the prompt except where mentioned in the retrieved report text. Passage lengths vary.

Lexical and hybrid retrieval each selected the lower-error policy on 7/12 presentations versus 6/12 without context. Both gained one correct choice each at caps32 and64, and lost one at cap128. Mean excess false accepts relative to the better historical policy rose from 0.722 to 0.750. These are four prompt presentations per cap on one set of historical folds. They measure interpretation of recorded outcomes. Prospective policy selection, cost-matched acquisition and prediction on new circuits require independent trials. [Retrieved packets](acquisition-packets.json) and [local-model scores](acquisition-rag-eval.json).

### Withheld-fold acquisition-policy choice

A deterministic policy selector uses false-accept differences from four folds to choose diversity or uniform random acquisition for the fifth, separately at each cap. Ties keep random. Differences average the three random seeds. Row-level transitions are reconciled against circuit identities, measured area, both predictions and aggregate cap counts. Across the five withheld folds, this selector incurred 0.67 additional false accepts at 32 LUT4 relative to always using random, and tied random at 64 and 128. At 64 LUT4, always choosing diversity would have saved 1.67 false accepts on the same retrospective sample. Four-fold evidence did not capture this aggregate benefit. These fractions are averages across seeds. Overlapping forest training sets and reuse of historical development folds limit independent generalization claims. [Per-fold evidence, choices and realized costs](fold-policy.json)

### Prioritizing synthesis checks

A frozen queue ranks circuits by the sum, over the three hardware caps, of the fractions of trees disagreeing with the forest's budget decision. A comparison queue ranks by distance to the nearest cap. Each selects the same floor of 10% of each historical panel before looking up measured labels. Uniform sampling has an exact expected yield equal to the measured mistake count times the sampled fraction. Each selected circuit resolves all three decisions. Each circuit/cap error counts once.

| Panel | Checks | Total mistakes | Tree-vote yield | Cap-distance yield | Uniform expected yield |
| --- | ---: | ---: | ---: | ---: | ---: |
| Synthetic | 19 | 34 | 10 | 9 | 3.36 |
| Applications | 32 | 9 | 9 | 5 | 0.88 |
| Arithmetic | 3 | 4 | 3 | 3 | 0.38 |

All ten synthetic mistakes caught by tree votes were false rejections. Cap distance caught four false acceptances there. Optimizing total error yield alone therefore misses the user's more consequential over-budget acceptances. The three panels differ in prevalence and historical overlap. Costs are measured in reviewed circuits, with archived outcomes serving as verification, and no new synthesis timing. Replay using `.venv/bin/python research/agent/verification_queue.py`. [Queue membership and cap-level outcomes](verification-queue.json)

### Verification queues targeting false acceptances

The directional vote queue sums tree disagreement only for caps at which the forest accepts the circuit. A matched margin queue ranks by distance below the closest accepted cap. We froze both definitions before replay and retained the prior batch sizes and stable tie order. On the synthetic panel, directional votes caught four of eleven false acceptances with 19 checks (three at cap32, one at cap64), versus zero for symmetric votes and five for the directional margin. All strategies missed the cap128 false acceptance. On applications, directional votes caught both false acceptances while the directional margin caught zero. On arithmetic, there were no false acceptances, and both directional queues missed all four false rejections. Positive scores and zero-score ties are both eligible to fill the fixed budget. The pre-existing symmetric replay still reproduces byte-for-byte. These historical results support separate tracking of each mistake type and cap. [Case identities and queue outputs](directional-queue.json)

### Prospective verification pilot

Twelve new formulas span three related synthetic templates and four parameter settings. Exact strings were checked against an inventory of 11,416 historical entries. The protocol used two checks per strategy. Predictions and queue identities were committed before obtaining synthesis labels. This pilot budget checks 2/12 circuits, compared with floor(10%) in the retrospective comparisons. All 12 labels were subsequently collected for scoring. The RTL simulation passed 4,272 sampled comparisons and the mapped LUT4 totals were independently recounted from the saved netlists.

The base MAE was 6.952 LUT4. There were zero base budget errors at 32, 64 or 128 on this panel. Directional votes and directional margin selected the same two circuits, with 1.10 combined label seconds. Symmetric votes selected a different pair, with 0.95 combined label seconds. These are sums of timings from the full serial measurement pass. Zero events leave relative detection sensitivity unidentified. Feature extraction and prediction freeze took 1.49 seconds and full verification plus measurement took 8.26 seconds. The scope is exact-formula novelty within related templates. [Frozen inputs and queues](queue-pilot/freeze.json), [outcome](queue-pilot/outcome.json), [raw synthesis and simulation evidence](queue-pilot/measurement-evidence.zip).

### Prospective within-template residual transfer

Use the first pilot's four synthesis labels per template to estimate each template's median signed residual (measured minus predicted LUT4). Apply that constant to new parameter values for the same template and clip back to the base model's budget-decision interval. Freeze predictions on 24 new exact formulas and choose the four closest to any budget in each template using only the base estimates. Measure the resulting 12 formulas. The original model weights are reused throughout.

On all 12 selected circuits the base MAE was 6.578 LUT4, versus 0.555 after correction. Positive-target MAPE fell from 5.984% to 0.918%, and worst underprediction from 17.373 to 1.497 LUT4. All three template means improved, with most absolute benefit in the first template. Both policies made zero budget mistakes. The intervention mechanically preserves base decisions and cannot fix an inherited misclassification. Predictions and selection preceded fresh labels, all 4,272 RTL comparisons passed, and all mapped LUT4 counts matched independent netlist recounts.

This small prospective test measures transfer across parameters within three known templates. It uses pilot labels unavailable to the base model and a sampling rule biased toward predicted boundaries. It provides no estimate for new application families. [Frozen pool and fitted offsets](template-pilot/freeze.json), [paired results](template-pilot/outcome.json), [measurement evidence](template-pilot/evidence.zip).

### Four additional arithmetic calibration templates

A frozen retrospective split alternates the eight archived parameters in each arithmetic-stress template between calibration and scoring. Swap the halves so every row receives one prediction from the other four labels. Each split fits a template median residual and keeps each original budget decision. This tests recalibration within four additional templates using 32 previously measured cases. It requires four labels for each template in each direction.

All four template mean errors fell. Pooled MAE decreased from 15.521 to 7.895 LUT4 and positive MAPE from 13.42% to 4.78%. Worst underprediction rose from 2.827 to 28.695 LUT4. The two half-sample offsets differed by more than 11 LUT4 in both constant-multiply templates, compared with less than 2 LUT4 in both signed-shift templates. These descriptive differences motivate testing whether variation in calibration residuals predicts the risk of applying a correction. Their predictive value requires new inputs and a rule fixed before measurement. [Calibration IDs, individual predictions and per-template metrics](residual-support.json)

### Prospective test of calibration stability

For each of the four arithmetic templates, compute the median residual from eight historical labels. Apply it only if the median offsets from the alternating halves differ by at most 4 LUT4. The threshold was an engineering choice informed by the prior retrospective diagnostic. We froze the rule and all three estimators before measuring 16 new exact formulas. This checks new parameter settings within familiar templates. The gate applied corrections on the two shift templates and abstained on both multiply templates.

| Estimator | MAE, LUT4 | Positive MAPE | Worst underprediction, LUT4 |
| --- | ---: | ---: | ---: |
| Base | 16.54 | 9.96% | 0.00 |
| Unconditional calibration | 5.82 | 2.98% | 23.28 |
| Stability-gated calibration | 14.14 | 5.65% | 1.68 |

All three estimators retained the same four false rejections at cap64 and zero false acceptances across the declared caps. The gate substantially reduced the tail regression of unconditional calibration, while giving up much of its average gain. Worst underprediction still exceeded the base result, so the experiment does not justify replacing the default. All 5,696 RTL comparisons passed and every area label was recounted from its netlist. [Frozen inputs and predictions](calibration-gate-pilot/freeze.json), [metrics](calibration-gate-pilot/outcome.json) and [measurement evidence](calibration-gate-pilot/evidence.zip).

### Calibration choices scored on later measurements

A cutoff-separated replay asks the local planner to minimize mean absolute area error by choosing the base forest or unconditional calibration for each of four arithmetic templates. The evidence arm supplies the template's two MAEs from the earlier arithmetic calibration study. The question-only arm uses the same options and ordering. For each template, cross both option orders and both answer-letter orders. Only after generating choices does the evaluator load the later 16-circuit synthesis record. This is a retrospective planner evaluation designed with knowledge of the experiment history. The predictor measurements themselves were prospective.

Both arms selected the lower-MAE candidate in 8/16 presentations and realized the same presentation-averaged MAE of 11.178 LUT4. Always choosing calibration scored 5.819 on this particular objective, and always choosing base scored 16.537. The planner task evaluated mean error alone. The underlying calibration candidate still worsened worst underprediction. There were four distinct decisions across related templates, each repeated four ways. This experiment used direct structured retrieval by template, so it isolates use of a relevant numerical record from search quality. [Prompts, logits, choices and scored outcomes](calibration-policy.json)

### Constrained calibration strength

The controller fits one interpolation weight per template between its base and calibrated estimates. On the earlier eight cross-fitted points it minimizes MAE subject to the template's observed worst underestimate staying within the base maximum. Absolute error is piecewise linear in this weight, so the evaluator checks feasible endpoints and zero-error breakpoints. Ties use the smaller weight. The fitted weights in template order were 0.262, 0.000, 0.884 and 0.827. Only the earlier revision supplies fitting labels.

On the later 16-circuit record, interpolated MAE was 12.048 LUT4 and positive MAPE 5.24%, compared with base values of 16.537 LUT4 and 9.96%. Worst underestimate was 0.168 LUT4 versus zero for base and 23.285 for full calibration. Budget decisions were identical at all three caps. A constraint satisfied on historical data can fail on later parameters. This controller was designed after the later study was known, so a new prospective cohort is required to assess its performance independently. [Weights and per-template outcomes](constrained-calibration.json)

### Prospective replay of frozen calibration weights

Reuse the four interpolation weights and all template offsets from their preceding committed revisions. Freeze estimates for the next four exact-new parameters per arithmetic template before measuring any labels. On these 16 circuits, the base, full and constrained estimators had MAE 19.672, 7.053 and 13.929 LUT4 respectively. Their largest underestimates were 0, 25.065 and 0 LUT4. Constrained interpolation improved mean error on three templates and used the base estimate on the fourth. All three methods made zero errors at the three caps. This panel supports parameter transfer of the frozen policy within known templates. It does not evaluate transfer to unseen templates or establish a general underprediction bound. The earlier panel's 0.168 LUT4 constrained underestimate remains part of the evidence. [Premeasurement predictions](frozen-weight-pilot/freeze.json), [paired results](frozen-weight-pilot/outcome.json), [RTL and synthesis evidence](frozen-weight-pilot/evidence.zip).

### Use the experimental constrained predictor

Run the following from the research branch in a normal Git clone with the frozen rule commit available. Choose a new output filename for every run.

```sh
.venv/bin/python research/agent/predict_calibrated.py \
  --candidates results/arithmetic-stress/candidates.json \
  --features results/arithmetic-stress/features.json \
  --output generated/calibrated-area.json
```

The command runs the authenticated base model on cached features, recognizes the four canonical formula patterns, and emits the base and interpolated estimates plus the template and weight. The parameter envelope is restricted to multiply constants 31 through 287 in increments of 16 and shift amounts 1 through 16. The envelope audit below records synthesis labels for every supported canonical formula. Other formulas use the base point. The coefficients come from the frozen research commit and the lookup uses no query labels. The runtime reproduced the 16 frozen-weight pilot estimates exactly, routed all 32 historical arithmetic cases, and returned the base estimate on four unsupported probes. These checks cover deployment fidelity of the research rule. Its cap-preserving design leaves existing budget mistakes intact.

### Finite routing-domain audit

The exact template matcher accepts 66 canonical formulas. Thirty-two provided calibration data, 16 were measured in the stability pilot and 16 more in the frozen-weight pilot. The remaining two use multiplication by 63 in different operator orders. We committed both estimates before measurement. XOR followed by multiplication measured 233 LUT4, against base 251.58 and constrained 242.67. Multiplication followed by XOR measured 202 LUT4, against 221.28 for both estimators because this template has zero correction weight. All 712 sampled RTL comparisons passed, and mapped counts were checked from the netlists. The 66 records cover a finite engineering envelope with mixed training and evaluation roles. They cannot be pooled as 66 independent test predictions. The agent can now answer which parameters have verified area evidence for this specific toolchain. Broader predictive transfer requires a new family or parameter domain. [Domain inventory](envelope-audit/freeze.json), [paired measurements](envelope-audit/outcome.json) and [raw evidence](envelope-audit/evidence.zip).

### Retrieve a measured cost by formula

For a known arithmetic formula, query the pinned measurement inventory directly. For example, `.venv/bin/python research/agent/measured_area.py 'xor(mul(in0,addi(0,63)),in1)'` returns 202 iCE40 LUT4 with its Git revision, outcome file and JSON pointer. Changing the operator order to multiply after XOR returns 233. An unmeasured formula returns `outside_measured_inventory`, which refers specifically to these 66 formulas. The lookup preserves calibration and evaluation provenance. Use it as an evidence tool for the planner. Using its labels as predictor outputs on the same evaluation records would invalidate an accuracy comparison.

### Prospective transfer to OR compositions

Assign each of two OR/multiply compositions the frozen weight and residual of its XOR/multiply counterpart. For two OR/signed-shift compositions, average the constrained predictions from the XOR and AND shift templates. This operator mapping was hand-specified before new measurements. The initial formula draft had historical matches. An ordered input-only novelty screen selected unused parameters before feature extraction and prediction freeze, with exclusions recorded. All 16 frozen formulas subsequently received verified synthesis labels.

MAE fell from 19.709 to 14.875 LUT4, and positive MAPE from 13.73% to 7.13%. Three template means improved. Multiply followed by OR inherited the source template's zero weight. Both estimators had zero underprediction, three false rejections at cap64 and zero false acceptances at the declared caps. All 5,696 sampled RTL comparisons passed. This is transfer to four closely related synthetic compositions under a declared structural mapping. The experimental CLI currently uses its earlier exact-template scope. [Prediction freeze and exclusions](operator-transfer-pilot/freeze.json), [results](operator-transfer-pilot/outcome.json), [raw evidence](operator-transfer-pilot/evidence.zip).

### Automatic source retrieval on circuit structure

The retriever parses the candidate and all four source templates into ordered trees. Parameter slots accept the earlier declared numerical ranges. Unchanged operators cost zero, substitutions within binary Boolean operators or between input identities cost one, and other changes are ineligible. Retrieve all nearest sources within two substitutions, average their constrained predictions and otherwise use the base. These are engineering choices informed by the OR pilot. Run `.venv/bin/python research/agent/structural_retrieval.py` to replay them.

The retriever matched all 16 previously measured OR cases to the same source sets as the prior hand assignment, producing 12 changed estimates and the same 14.875 LUT4 MAE. Across 192 historical synthetic benchmark circuits and 327 application circuits, zero matched. The rule therefore supplies an executable structural analogy on the studied compositions, with no measured application coverage. This is retrospective attribution fidelity, and a fresh matched family is needed to test the automatic mapping itself prospectively. [Matches, source identities and results](structural-retrieval.json).

### Prospective automatic source selection under operand reuse

The unchanged structural matcher assigned calibration sources to 16 exact-new formulas spanning four deliberately related compositions. Inputs included same-operand Boolean operations, where expression syntax can survive while the mapped logic simplifies. Source identities and predictions were committed before the first synthesis label. MAE fell from 12.912 to 9.514 LUT4, and positive-target MAPE fell from 23.41% to 15.71%. The worst underestimate increased from 5.083 to 13.992 LUT4. The AND-then-multiply subgroup worsened in mean error, the multiply-then-XOR subgroup stayed unchanged, and both shift subgroups improved. Both estimators retained three false rejections at cap32 and zero false accepts across the tested caps. All 5,696 sampled RTL checks passed. These 16 formulas are distinct strings, and same-operand simplification limits circuit-level diversity. The tail regression prevents promoting the automatic routing policy. [Frozen source assignments](retrieval-transfer-pilot/freeze.json), [measured results](retrieval-transfer-pilot/outcome.json), [synthesis evidence](retrieval-transfer-pilot/evidence.zip).

### Prospective feedback-conditioned abstention

The controller retrieves the first operand-reuse trial at a fixed Git revision. For each of its four expression patterns it permits the structural correction on subsequent parameters only when the previous four measurements showed strictly lower mean error and no higher worst underestimate. It therefore approved both shift templates and withheld both multiply corrections. All decisions and predictions were committed before measuring the next 16 exact-new parameters. No forest fit or language-model invocation was part of this trial.

The base, unconditional retrieval and feedback-conditioned estimators scored MAE 18.894, 13.226 and 15.378 LUT4 respectively. Their largest underestimates were 0, 0.599 and 0 LUT4. All three had four false rejections at cap32 and zero false acceptances at caps32/64/128. The gate protected the tail, at a cost of 2.152 LUT4 in mean error relative to unconditional retrieval. This comparison reuses the same four synthetic templates across parameter batches, including four zero-area outcomes. Evidence of broader family transfer remains limited. [Resolved prior evidence and frozen decisions](feedback-abstention-pilot/freeze.json), [measured comparison](feedback-abstention-pilot/outcome.json), [RTL and synthesis evidence](feedback-abstention-pilot/evidence.zip).

### Residual retrieval across application programs

Hold out one application program at a time, excluding every physical formula belonging to that program from the residual index, including shared formulas. Retrieve by ordered operator tree with input identities intact and immediate values masked. Require four distinct source formulas, apply their median measured residual and preserve each base budget decision. This tests cross-program support on an already studied application panel. The underlying base predictor has known historical training overlap.

Across 521 program/formula memberships, 109 met the support rule and only one estimate changed. Primary family-macro MAE rose from 0.506605 to 0.506902 LUT4. All five nonempty program worst-underprediction values and all cap decisions were unchanged. The empty recursion program remains recorded. The 109 memberships are not independent circuits. Structural matches were available, but their corrections supplied almost no effective coverage. Run `.venv/bin/python research/agent/application_retrieval.py` for the per-program source IDs and predictions. [Cross-program measurements](application-retrieval.json)

### Application error concentration and measurement priorities

Exclude the 105 application formulas appearing exactly in the base training records. On the remaining 222 unique circuits, the ten largest absolute errors account for 52.2% of total absolute error. The largest was a pair of unsigned comparisons combined by OR in the ammunition workload, predicted at 44.66 versus a measured 1 LUT4.

For each program, reserve the floor of 10% of its unmatched circuits for verification. Compare ranking by forest disagreement, predicted area, and an error regressor trained on other programs. The regressor fits log absolute error to log-transformed base prediction, tree disagreement and count of out-of-range features using standardized ridge regression. All memberships of the target program are excluded from fitting. Disagreement captured 50.5–61.8% of absolute error in the four programs with a nonzero check budget. Ridge captured 50.5–61.4%, and area captured 7.3–24.9%. These are per-program shares, and shared formulas prevent treating the programs as independent. The outcome measures error exposed by checking circuits. The effect of adding such circuits to a training set requires a separate retraining evaluation. [Selected circuit IDs and error breakdown](application-triage.json)

### Cross-program acquisition with actual refitting

For each of five nonempty held-out programs, add 16 distinct measured circuits from the other programs to the original 1,665-row training matrix. Exclude every formula belonging to the held-out program from the acquisition pool, and restrict both acquisition and scoring to formulas absent from the original fitting data. The two strategies use frozen base-tree disagreement or one fixed uniform random draw per program. A no-addition refit reproduces the saved base predictions on the entire application panel exactly. The five test groups have overlapping program memberships and the one-circuit factorial program carries one-fifth of the macro mean.

Mean of held-program MAEs was 0.81846 LUT4 for base, 0.79756 for random and 0.77682 for disagreement. Disagreement improved four programs versus base and tied factorial. Across program memberships it introduced one cap32 mistake and repaired none. Random fixed two cap32 mistakes and introduced none. The remaining cap decisions were unchanged. This is an archived-label application transfer result with eleven fixed single-thread fits and one random draw per program. It is not a replacement score for the original full 327-circuit family-macro endpoint. [Choices, predictions and metrics](application-refit.json).

### Application refits with constrained corrections

Replaying both frozen acquisition arms with per-case cap projection removed all changes to base budget decisions. The disagreement refit retained mean program MAE of 0.77681 LUT4, but its largest underestimate rose from 17.117 to 17.690 and two programs worsened on that tail metric. Following that result, we froze a second diagnostic allowing only upward corrections within the same budget interval. Mean program MAE was then 0.76054 for disagreement and 0.76841 for random versus 0.81846 for base. The worst underestimate remained 17.117 by measurement, and a pointwise upward correction mathematically cannot increase it. Three program means improved, factorial tied, and ammunition worsened by 0.00219 LUT4 for the disagreement arm. The rule can increase overestimates and preserves existing cap mistakes. This comparison reused the prior predictions after observing failures, so the aggregate gain needs new independent validation. [Cap projection](application-policy.json) and [upward ablation](application-upward-policy.json).

### Prospective application-derived QOI circuit test

The next workload used QOI encode/decode at upstream commit ffb2d2cb74a1de60819b21b939f7209aa53e91c1, compiled with xPack GCC 15.2.0 for RV32IM at O2. The extractor assigned one artificial visit per instruction to enumerate static candidates. These counts do not measure workload frequency. Allocator and memset symbols were linked to fixed dummy addresses for disassembly. The ELF is an extraction artifact and was never executed as an application. The source and MIT notice are retained with the experiment.

Extraction yielded 70 distinct formulas. An exact-string historical filter left 51, and the predeclared SHA256 ordering selected 16 before inference or label access. Using the original 1,665 fitting rows, each acquisition arm added 16 labels from the prior application panel. Both forests applied the already defined upward-only cap-preserving policy. Predictions and selection were committed before measuring QOI labels.

On the 16 circuits, MAE was 1.010625 LUT4 for base, 1.006875 for disagreement acquisition and 1.037292 for random. The disagreement model changed only two estimates, by 0.01 and 0.05 LUT4, both in the correct direction. Positive-target MAPE uses 11 circuits, with five zero-area targets retained in MAE. Every policy kept one false rejection at cap32 and zero false accepts. All 5,696 sampled RTL comparisons passed. This is a small prospective area-transfer signal on statically extracted application formulas. Functional CPU integration, dynamic coverage and unseen structural-family generalization are untested. [Freeze and build provenance](qoi-pilot/freeze.json), [outcomes](qoi-pilot/outcome.json), [raw netlists and ELF](qoi-pilot/evidence.zip), [upstream source](https://github.com/phoboslab/qoi/tree/ffb2d2cb74a1de60819b21b939f7209aa53e91c1).

### Complete remaining QOI pool

The follow-up froze all 35 remaining exact-new formulas from the same static build before measuring them. Acquisition batches, training parameters and upward-only budget projection were unchanged. This exhausted the 51-formula eligible pool without selecting additional formulas by observed error. The follow-up protocol was chosen after the first 16 outcomes.

| Estimator | MAE (LUT4) | Positive MAPE | Worst underestimate (LUT4) |
| --- | ---: | ---: | ---: |
| Base | 5.2258 | 326.84% | 35.3533 |
| Disagreement acquisition | 4.8443 | 326.33% | 30.8267 |
| Random acquisition | 5.0656 | 328.16% | 32.4500 |

Disagreement improved MAE by 7.30%. All arms retained five false rejections at cap32 and one false acceptance at cap64. The 12,460 sampled RTL comparisons passed, and each mapped LUT4 count was independently recounted from its netlist. MAPE includes 29 positive targets and excludes six zeros. Two one-LUT comparison compositions still have predictions above 42 LUT4, exposing a substantial remaining weakness. The mixed shift/add/subtract circuit measured at 92 LUT4 remains incorrectly accepted under cap64. Future changes need to address both comparison simplification and arithmetic underprediction, with semantic and synthesis audits before interpreting the one-LUT cases as training targets.

Across both sequential cohorts, descriptive pooled MAE is 3.9034 for base, 3.6404 for disagreement and 3.8018 for random. This is one workload with exact-string novelty filtering and potentially related circuits. The pooled result does not establish independent workload generalization. No model is promoted. [Frozen predictions](qoi-remaining/freeze.json), [measurements](qoi-remaining/outcome.json), [error analysis](qoi-remaining/analysis.json), [raw evidence](qoi-remaining/evidence.zip). Reproduce the bounded follow-up with `qoi_remaining.py freeze --prefix <toolchain-prefix>` and `qoi_remaining.py measure` in a separate output location after preserving the existing records. Output files deliberately refuse overwrites.

### Resource-vector audit changes the interpretation of area errors

The largest QOI overprediction targets use one LUT4 **and 61 carry cells**. Their one-LUT label counts only the LUT resource. It does not represent total occupied logic cells. The [Lattice iCE40 LP/HX data sheet](https://www.latticesemi.com/-/media/LatticeSemi/Documents/DataSheets/iCE/FPGA-DS-02029-4-3-iCE40-LP-HX-Family-Data-Sheet.ashx?document_id=49312) describes carry logic alongside the LUT in each logic cell. For these mapped combinational netlists, `max(LUT4, carry)` supplies a resource-count lower bound on logic cells. Packing constraints can require more cells, so this is not a placed-area estimate. Adding LUT and carry counts would also incorrectly assume they cannot share a cell.

The archive audit verifies freeze and archive hashes, recounts both resources from every netlist and cross-checks synthesis metrics. Eight of 51 QOI circuits use more carry cells than LUT4s. Five circuits fit a measured 32-LUT budget but exceed a 32-cell lower bound. The disagreement predictor rejects all five at cap32, so these LUT-target false rejections cannot simply be described as bad physical-capacity decisions. Its existing cap64 false acceptance remains a violation of the resource lower bound as well.

The historical LUT4 metrics remain valid for their declared target. Future hardware-feasibility models need separate carry and LUT estimates, followed by packing/placement validation. Improving LUT MAPE alone could remove a useful rejection without establishing physical fit. The evidence controller should retrieve resource type and mapping provenance with each label and reject proposals that silently substitute LUT4 for total area. This audit adds no training or synthesis jobs. Run `.venv/bin/python research/agent/qoi_resources.py` to reproduce [all 51 resource vectors](qoi-resources.json). Source RTL sampling does not prove post-mapping equivalence, which remains a separate verification requirement.

### First separate carry predictor

Seven historical training-data cohorts retain carry labels and cached features, providing 256 distinct circuits. Validation directories and QOI labels are excluded from fitting, and the script checks exact-formula separation from QOI. A single 300-tree ExtraTrees regressor uses the existing 217 features and fixed parameters. The constant comparator predicts the training-label median. This is a retrospective diagnostic on the already consumed 51-circuit QOI panel.

| Carry estimator | MAE (carry cells) | Worst underestimate | Comparison-subset MAE |
| --- | ---: | ---: | ---: |
| Training median | 26.4314 | 21.0000 | 16.5000 |
| ExtraTrees | 6.8843 | 35.6767 | 26.4821 |

The overall gain hides a worse underprediction tail and worse comparison-subset accuracy. None of the 256 training formulas contains a comparison operator. This supports targeted comparison coverage as the next intervention, with independent validation required afterward. The original 1,665-row LUT training table lacks carry labels in that table; this prototype does not imply those labels are unavailable in every historical artifact. It does not replace the deployed LUT model or establish physical-budget safety. QOI resource labels were authenticated against archived netlists by the preceding audit; historical training labels here are read from retained JSON and have not been independently re-audited by this script.

Run `.venv/bin/python research/agent/carry_baseline.py` for the fixed one-fit experiment. [Source cohorts, every prediction and metrics](carry-baseline.json). Feature extraction can reuse its local cache, and the experiment performs no new target synthesis.

### Typed resource evidence for the agent

`resource_evidence.py` authenticates all 256 historical carry-training formulas against revision-pinned archived metrics and netlists. Both resource counts agree for every formula, and the missing comparison coverage is confirmed. The archive members must match the SHA256 references in the retained labels. This establishes consistency of saved labels and mapped netlists, not equivalence to source semantics or physical packing.

The lookup returns separate `lut4` and `carry` measurements with source pointers and training roles. Asking for `logic_cells` returns only the mapped-resource lower bound. A lower bound below a requested cap produces `requires_packing_validation`, never a physical-fit confirmation. Training evidence is explicitly ineligible as independent evaluation. This is a callable structured retrieval tool; it is not yet wired into the language-model planner. Exact formula misses abstain.

Example: `.venv/bin/python research/agent/resource_evidence.py 'sll(addi(in0,2),andi(in1,31))' --resource carry --cap 32`. Run without a formula to reproduce the [label audit](resource-label-audit.json). Two contract tests cover the dangerous one-LUT/61-carry case, unknown formulas, unsupported resource types and invalid budgets. The evidence revision is fixed so later dataset edits cannot silently change answers.

### Prospective comparison coverage for carry prediction

Sixteen new comparison-template circuits augment the 256 audited training records. The four templates cover unsigned comparison after an offset, OR of unsigned comparisons, signed comparison after an offset, and a comparison feeding addition. An exact-string historical screen selects eight parameters per template, reserving four for training and four for testing. The plan was committed before measurements; both fixed 300-tree models' held-out predictions were committed before test synthesis. No hyperparameter selection was performed.

| Carry model | Test MAE | Worst underestimate | Cap64 lower-bound false accepts |
| --- | ---: | ---: | ---: |
| Original 256 training circuits | 32.9702 | 40.5533 | 8 |
| Add 16 comparison circuits | 0.6931 | 2.8333 | 0 |

All four template means improved. For the budget diagnostic, both arms use the same frozen base LUT estimate and combine it with predicted carry using `max`. The target is the measured mapped-resource lower bound, not packed physical area. False rejections were zero for both arms at caps32/64/128, and false accepts at caps32/128 were also zero. Thus the lower-bound classification improved on this batch, without proving that accepted circuits physically fit.

Training and testing each passed 5,696 sampled RTL comparisons, for 11,392 total. Both mapped resources were recounted from each netlist. Compute used 32 target syntheses, two single-thread forest fits and one feature-extraction worker. This is prospective parameter transfer within four deliberately covered templates. It does not establish unseen-template or application transfer, and the deployed model remains unchanged. [Plan](carry-coverage/plan.json), [frozen predictions](carry-coverage/freeze.json), [test results](carry-coverage/outcome.json), [artifact hashes](carry-coverage/manifest.json). `carry_coverage.py` separates prepare, train, freeze and test stages and refuses output overwrites. Raw evidence is retained in the train/test ZIP archives.

### Carry transfer beyond the added training templates

The same 256-row control and 272-row coverage training sets were refit with unchanged parameters for a second prospective batch. All 16 test predictions were committed before target measurement. The batch includes XOR of unsigned comparisons, AND of signed comparisons, a shifted offset followed by subtraction, and XOR feeding addition. Each template contributes four new constants. Input-only exact-string screening excludes recorded historical formulas; this is not proof of semantic independence.

| Endpoint | Control | Comparison coverage |
| --- | ---: | ---: |
| Carry MAE | 15.5258 | 2.1438 |
| Worst carry underestimate | 40.6767 | 4.0500 |
| Cap64 mapped-lower-bound false accepts | 4 | 0 |
| XOR/add control MAE | 1.6108 | 1.9392 |

Three template means improved; the XOR/add arithmetic control regressed by 0.3283 carry cells. There were no false rejections at caps32/64/128 and no false accepts at caps32/128 for either arm. Lower-bound decisions combine the unchanged base LUT predictor with the respective carry predictor. They remain distinct from packed capacity or timing guarantees. All 5,696 sampled RTL comparisons passed; both mapped resource counts were checked against netlists. This bounded run used two fits and 16 target syntheses, reusing the earlier training labels. It provides fresh structural-transfer evidence for these related synthetic compositions, with a retained subgroup regression and no application-wide promotion. [Frozen predictions](carry-transfer/freeze.json), [outcomes](carry-transfer/outcome.json), [hashes](carry-transfer/manifest.json), [raw evidence](carry-transfer/test-evidence.zip).

### Carry evidence enters the proposal loop

`proposal_context.py carry` now retrieves the two carry experiment receipts at a fixed Git revision, verifies the plan/training/freeze hash links, and recomputes average, subgroup, tail and budget metrics from saved labels and predictions. The structured packet includes resource units and source paths. It returns `hold_for_regression` because `E18` records the XOR/add control MAE increase from 1.6108 to 1.9392. The prompt asks for a bounded follow-up addressing that evidence, retaining every budget endpoint and fresh validation. This integrates carry evidence into the existing proposal-context entry point; it does not claim an LLM has generated or executed a successful repair.

The reviewer rejects incomplete panels, negative/nonfinite predictions and invalid resource counts. Two tests verify the actual subgroup hold and malformed-panel rejection. The gate is an engineering decision rule, not a statistical significance test. Input consistency checks do not establish independent workload generalization or mapped-netlist equivalence. Even a regression-free receipt requires application and physical validation before a broader promotion claim. [Review implementation](review_carry.py), [citation-addressable packet](carry-proposal-context.json).

### Local proposal generation on the carry feedback

The cached Qwen2.5 0.5B four-bit model received the carry review packet in three evidence-order rotations, with greedy decoding and a 200-token response limit. All three full-packet outputs copied evidence instead of producing a proposal and were truncated. A subsequent compact-format experiment rendered all metrics to four decimal places, retaining their IDs and ordering variants. Its three outputs looked like proposals but all cited numeric `1` instead of the observed regression ID `E18`. Two also exceeded the two-fit limit. Removing outer Markdown fences for diagnosis did not make any proposal valid.

| Presentation | Attempts | Valid proposals | Main observed failure |
| --- | ---: | ---: | --- |
| Full evidence objects | 3 | 0 | Evidence copying and truncation |
| Compact metric lines | 3 | 0 | Wrong citation; two over-budget proposals |

No proposal was executed. The validator checks exact schema, allowed actions, regression citation, integer compute caps and nonempty hypothesis. It explicitly does not certify hypothesis semantics or authorize execution. Its contract test covers incorrect citations, excessive budgets, invalid types and malformed responses. This is a tiny authored development comparison with a sequential prompt revision, not an independent estimate of general planner quality. The available local model is not reliable enough for autonomous experiment planning under this interface. Structured deterministic control remains necessary; a stronger planner or constrained generation requires a separate evaluation.

Run `carry_planner.py <local-model-directory>` in the isolated MLX environment, optionally with `--compact`. [Full-packet responses](carry-planner.json), [compact responses](carry-planner-compact.json), [validator and generator](carry_planner.py). Six local generations used at most 1,200 output tokens and launched no synthesis or fitting jobs. Model-weight and evidence-packet hashes are retained with both reports.

### Prospective comparison routing preserves arithmetic controls

After the local planner failed validation, a deterministic engineering intervention routed formulas containing `slt`, `slti`, `sltu` or `sltiu` to the coverage carry model and retained the control model elsewhere. The AST rule is independent of target labels. It was chosen after the previous subgroup regression, then frozen before measuring 16 further exact-new parameters across the same four transfer templates. This follow-up tests parameter generalization within those templates.

| Carry estimator | MAE | Worst underestimate | Cap64 false accepts / rejects |
| --- | ---: | ---: | ---: |
| Control | 15.3677 | 40.5467 | 4 / 1 |
| Coverage everywhere | 1.9981 | 3.9433 | 0 / 1 |
| Comparison routing | 2.8473 | 6.2400 | 0 / 1 |

Routing improved both comparison groups and exactly preserved both arithmetic groups relative to control. The coverage-everywhere arm again worsened XOR/add error, from 1.5000 to 2.0483. Routing avoids that regression but gives up a gain on shift/subtract and has higher average and tail errors than unrestricted coverage. Every arm retains one false rejection at cap64. Other tested caps have zero errors. All budget metrics concern the mapped-resource lower bound, with the same base LUT estimate across arms.

All 5,696 sampled RTL comparisons passed. Two fixed forest fits and 16 target syntheses completed with one worker. The routing contract test checks preservation, nested comparison detection and input-length rejection. No deployed model was changed. Broader application transfer, other comparison structures, packed capacity and timing remain open. [Frozen ablation](carry-routed/freeze.json), [results](carry-routed/outcome.json), [artifact hashes](carry-routed/manifest.json), [raw evidence](carry-routed/test-evidence.zip), [router](carry_router.py).

### Retrospective application stress test of carry routing

Refit the same two carry models and score all 51 already measured QOI circuits, including the eight comparison formulas. The control reproduces every prior carry-baseline prediction exactly. Neither model fits QOI labels. The panel has already informed diagnostics, so this is a retrospective stress test and does not provide a new independent validation claim.

| Carry estimator | Overall MAE | Comparison MAE | Non-comparison MAE | Worst underestimate |
| --- | ---: | ---: | ---: | ---: |
| Control | 6.8843 | 26.4821 | 3.2382 | 35.6767 |
| Coverage everywhere | 4.9380 | 9.3608 | 4.1151 | 16.5167 |
| Comparison routing | 4.1986 | 9.3608 | 3.2382 | 16.5167 |

Routing improves all eight comparison cases and preserves the other 43 predictions. Every arm retains one mapped-lower-bound false rejection at cap32 and one false acceptance at cap64. The cap64 miss is `sub(slli(add(in0,in1),2),in1)`, measured at 92 LUT4 and 59 carry cells. Its LUT prediction is 56.65 while its carry prediction is already 59.73. This identifies a LUT-model deficiency that further carry training alone cannot repair. The largest remaining carry errors involve nested comparison compositions. These two failure mechanisms should be treated separately in subsequent coverage and evaluation.

The diagnostic uses two fixed single-thread fits and cached/pre-target feature extraction, with no new target synthesis. All QOI labels are rechecked through the archived resource audit. [Predictions and provenance](carry-qoi/freeze.json), [metrics and individual budget mistakes](carry-qoi/outcome.json), [ranked residual cases](carry-qoi/error-analysis.json), [replay script](carry_qoi.py). The combined budget diagnostic uses the unchanged base LUT predictor, rather than the separate earlier QOI LUT-acquisition model. Packed hardware feasibility remains unmeasured.

### Literature-informed budget-risk evaluation

[Learn then Test](https://arxiv.org/abs/2110.01052) treats calibration as hypothesis testing and supports risk control over candidate policies. Its relevance here is to freeze candidate policies, reserve calibration evidence and account for multiple tested choices. [Conformal Risk Control](https://arxiv.org/abs/2208.02814) controls expected monotone loss under its assumptions. A hardware margin can make the unconditional unsafe-acceptance indicator monotone, but the violation fraction *among accepted circuits* need not be monotone because the denominator changes. These are different targets. Applying a conformal method without defining the loss and sampling assumptions would not establish our intended guarantee.

The new `budget_risk.py` reports acceptance denominators and conditional violation counts from the frozen router predictions. It computes illustrative one-sided exact binomial upper bounds, including a three-cap Bonferroni calculation. These are hypothetical IID fixed-policy diagnostics, not confidence claims for our correlated, adaptively studied datasets. The tool explicitly returns `insufficient_independent_data_for_certification`.

| Panel / cap | Accepted | Unsafe accepts | Hypothetical IID 95% upper bound |
| --- | ---: | ---: | ---: |
| Fresh parameter batch / 64 | 4 | 0 | 52.71% |
| Consumed QOI / 64 | 44 | 1 | 10.33% |
| Consumed QOI / 128 | 51 | 0 | 5.70% |

For planning only, zero failures in 59 independent accepted samples supports a one-sided 95% upper bound at 5% for a single predeclared policy/cap. Testing three caps with Bonferroni requires 80 zero-error accepted samples per cap. These counts are not total circuit counts and do not authorize pooling correlated template variants. Additional policy selection requires further multiplicity handling or an untouched final test. The 5% target is illustrative, not an approved hardware reliability requirement.

Next evaluation design should freeze the resource target, model and margin candidates; separate fitting, calibration and final validation; draw application-level units from a declared workload population; record acceptance coverage alongside conditional risk; and evaluate packed resource consumption before any physical-capacity claim. Current evidence supports descriptive improvements only. [Recomputed risk diagnostics](budget-risk.json), [implementation](budget_risk.py). Two tests cover exact zero-error bounds, empty acceptance, multiplicity and invalid counts. This evaluation change uses no model fitting or synthesis.

### Packed logic-cell audit exposes additional budget mistakes

The installed nextpnr-ice40 tool packed all 51 archived QOI netlists using HX8K/CT256, seed 1, one thread and automatic IO. The [official nextpnr project](https://github.com/YosysHQ/nextpnr) documents the Yosys-to-nextpnr flow; this experiment uses the locally supported `--pack-only` option. The tool binary hash, commands, mapped inputs, packed JSON and logs are retained. Every packed `ICESTORM_LC` count was checked against its utilization log.

| Cap (logic cells) | Lower-bound false accepts | Packed-count false accepts |
| --- | ---: | ---: |
| 32 | 0 | 7 |
| 64 | 1 | 9 |
| 128 | 0 | 0 |

These are the fixed carry router combined with the unchanged base LUT predictor, evaluated retrospectively. Packed-count false rejections are zero at all three caps. Eight circuits at cap32 and eight at cap64 fit the measured resource lower bound but exceed the packed count cap. For example, one LUT plus 61 carry cells becomes 66 packed logic cells after packing and carry-chain legalization. This shows why the earlier lower-bound results could not establish hardware fit.

The target now includes the packer's constant and carry-chain support cells for isolated top-level datapaths. Placement, routing, timing and processor integration are still unmeasured; a CPU-integrated design can share or change support logic. These counts must not be silently substituted into frozen LUT4 benchmarks. They motivate a separate packed-cell target and evaluation endpoint. No forest was retrained, and no synthesis labels were replaced. [Packed results and commands](qoi-packing/outcome.json), [raw evidence](qoi-packing/evidence.zip), [replay script](qoi_packing.py).

### First direct packed-cell predictor

Pack all 256 audited historical training netlists and the 16 comparison-coverage training netlists with the same nextpnr binary and HX8K/CT256 settings used for QOI. Train one fixed 300-tree ExtraTrees model on the existing 217 pre-target features, using packed `ICESTORM_LC` counts as labels. All 272 training counts match their utilization logs, and no exact QOI formula appears in fitting. The QOI panel remains consumed retrospective evidence.

| Estimator against packed labels | MAE (cells) | Worst underestimate | Cap32 false accepts | Cap64 false accepts |
| --- | ---: | ---: | ---: | ---: |
| Existing LUT/carry maximum | 5.2418 | 35.2733 | 7 | 9 |
| Direct packed-cell forest | 7.2639 | 21.8300 | 3 | 5 |

Both estimators have zero false rejections at caps32/64/128 and zero false acceptances at cap128. Learning the packed target reduces budget misses and the underprediction tail, but worsens average accuracy. The packed forest is therefore an experimental baseline, with no promotion. The comparison also changes training scope: the direct forest has 272 fitting circuits while the LUT component of the reference uses its original larger training set. These results cannot isolate target choice from training coverage.

The run uses 272 pack-only jobs, one single-thread model fit, and no new synthesis. Retained packed netlists and logs establish target provenance. No placement, routing or timing is measured. [Training records, predictions and metrics](packed-baseline/outcome.json), [largest remaining errors](packed-baseline/largest-errors.json), [raw packing evidence](packed-baseline/evidence.zip), [replay script](packed_baseline.py). The next improvement should test coverage or calibrated correction against this explicit packed target while retaining average, tail and cap endpoints together.

### Packed-model correction diagnostic

Compare two fixed combinations of the existing LUT/carry surrogate and the direct packed forest on consumed QOI labels. Equal averaging gives each predictor half weight. Upward-only correction takes their maximum. Neither rule was calibrated on a separate set, so this is post-hoc development analysis.

| Packed-cell estimator | MAE | Worst underestimate | Worst overestimate | Cap32 / cap64 false accepts |
| --- | ---: | ---: | ---: | ---: |
| LUT/carry surrogate | 5.2418 | 35.2733 | 3.3933 | 7 / 9 |
| Direct packed forest | 7.2639 | 21.8300 | 26.6800 | 3 / 5 |
| Equal average | 4.5378 | 21.6733 | 12.3333 | 6 / 5 |
| Upward-only correction | 6.8203 | 21.5167 | 26.6800 | 3 / 5 |

Every arm has zero false rejections at the tested caps and zero cap128 false accepts. Equal averaging improves mean error and budget counts relative to the surrogate but increases worst overprediction. Upward-only correction protects against new false acceptances relative to the surrogate by construction, yet worsens mean error and can create false rejections on other data. Neither is promoted. The equal-average candidate needs frozen predictions on a new circuit panel, including comparison, arithmetic and low-resource wiring cases, before any independent improvement claim.

[All paired predictions, mistake transitions and source hashes](packed-correction.json), [replay script](packed_correction.py). This diagnostic performs no new fits, target synthesis or packing. It does not repair the target-model training imbalance or certify physical feasibility.

### Fresh packed-target validation of equal averaging

The equal-average rule was frozen before measuring 16 exact-new formulas across four templates: unsigned-comparison OR, shifted add/subtract, add with arithmetic right shift, and immediate AND masks. The reference LUT/carry models and direct packed forest use the unchanged fitting records and parameters. Test netlists were synthesized and packed with the same tool binary and HX8K/CT256 settings as the archived training labels.

| Packed-cell estimator | MAE | Worst underestimate | Worst overestimate | Budget mistakes |
| --- | ---: | ---: | ---: | --- |
| LUT/carry reference | 10.2331 | 25.3233 | 2.0600 | 1 false accept at cap32 |
| Direct packed forest | 14.9190 | 5.1267 | 27.5433 | 4 false rejects at cap128 |
| Equal average | 7.3485 | 8.5200 | 12.7583 | 0 at caps32/64/128 |

Equal averaging improves overall MAE by 28.19% and removes the reference's observed budget mistake, but fails subgroup preservation. Add-with-arithmetic-shift MAE rises from 1.9208 to 12.1817 cells, and immediate-mask MAE rises from 2.0333 to 6.0521. Comparison OR and shifted arithmetic improve. The direct forest exhibits larger overprediction on the low-resource groups. These failures are retained and prevent promotion under the current subgroup criterion.

All 5,696 sampled RTL comparisons passed. Packed counts independently match the nextpnr utilization logs. Compute used three fixed single-thread fits, 16 target syntheses and 16 packing jobs, with one feature worker. The panel is intentionally constructed synthetic evidence, with some related arithmetic templates from prior work. It does not establish independent application performance or statistical risk certification. [Frozen paired predictions](packed-validation/packed-freeze.json), [measured results](packed-validation/outcome.json), [artifact hashes](packed-validation/manifest.json), [synthesis evidence](packed-validation/test-evidence.zip), [packing evidence](packed-validation/packing-evidence.zip). The deployed model remains unchanged.

### Added packed training coverage fixes the studied template errors

The previous 16-circuit packed validation batch is explicitly consumed as development training, increasing the packed-model fit from 272 to 288 circuits. Its historical evidence remains unchanged. Before new measurements, freeze the original and expanded direct forests and both equal-average variants on the next 16 exact-new formulas from the same four templates. The test strings are disjoint from the added training strings. This is within-template parameter transfer, not new application or structural-family validation.

| Estimator | Packed-cell MAE | Worst underestimate | Worst overestimate |
| --- | ---: | ---: | ---: |
| LUT/carry reference | 10.2021 | 25.8367 | 2.0400 |
| Original packed forest | 14.0587 | 4.2133 | 23.9833 |
| Original equal average | 6.9721 | 7.9183 | 11.1167 |
| Expanded packed forest | 0.0896 | 0.0633 | 0.3667 |
| Expanded equal average | 5.0658 | 12.8867 | 1.0200 |

The expanded direct model improves all four template means relative to the reference, to 0.0342, 0.0358, 0.2883 and 0 cells. It has zero false acceptances or rejections at caps32/64/128. All other arms also have zero errors except the original direct forest's four cap128 false rejections. Thus this panel demonstrates accuracy recovery without new budget errors, but offers little boundary-risk discrimination. Closely related constants can have identical packed costs, limiting what near-zero error establishes.

All 5,696 sampled RTL comparisons passed and packed counts match utilization logs. Four fits, 16 syntheses and 16 packing jobs completed with one worker. The expansion-plan's four-fit bound supersedes the generic three-fit description inherited in plan.json. No model is promoted. A subsequent test must change circuit composition and include application-derived cases before generalizing the coverage gain. [Frozen predictions and consumed-training provenance](packed-expansion/packed-freeze.json), [results](packed-expansion/outcome.json), [hashes](packed-expansion/manifest.json), [synthesis evidence](packed-expansion/test-evidence.zip), [packing evidence](packed-expansion/packing-evidence.zip).

### Changed compositions expose packed-model negative transfer

Keep all 288 packed training circuits fixed and test 16 exact-new formulas from four changed compositions: XOR of comparisons, shifted subtraction feeding addition, subtraction of an arithmetic shift, and XOR with an immediate mask. All five estimators' predictions were committed before synthesis and packing. This changes operator composition while retaining related formula structures and parameter ranges.

| Estimator | Packed-cell MAE | Worst underestimate | Cap64 / cap128 false accepts |
| --- | ---: | ---: | ---: |
| LUT/carry reference | 12.9827 | 36.2867 | 1 / 4 |
| Original packed forest | 7.0694 | 8.5467 | 1 / 0 |
| Original equal average | 9.5048 | 22.4167 | 1 / 4 |
| Expanded packed forest | 10.8490 | 19.3767 | 1 / 4 |
| Expanded equal average | 11.3562 | 27.8317 | 1 / 4 |

Expanded training improves comparison-XOR and masked-XOR error relative to the original packed forest, but worsens the two arithmetic compositions. Most importantly, it introduces four cap128 false acceptances that the original packed forest avoided. All arms have zero false rejections and zero cap32 false accepts. The expanded forest must not replace the original globally. The near-zero preceding result reflected covered-template behavior and did not predict structural transfer. The original packed forest also remains imperfect, including its cap64 failure and a masked-XOR subgroup regression versus the reference.

All 5,696 sampled RTL comparisons passed and packed counts match utilization logs. Four fixed single-thread fits, 16 syntheses and 16 packing jobs were used. [Frozen predictions](packed-structural/packed-freeze.json), [outcomes](packed-structural/outcome.json), [new budget failures by formula](packed-structural/regressions.json), [hashes](packed-structural/manifest.json), [synthesis evidence](packed-structural/test-evidence.zip), [packing evidence](packed-structural/packing-evidence.zip). This negative transfer result is retained as a required regression panel for subsequent model development; using it for development consumes its independent-test role.

### Packed-model evidence enters the automated review loop

`proposal_context.py packed_expansion` now emits a revision-pinned packet for the 272-to-288-row intervention. The reviewer recomputes average, subgroup, tail and cap metrics from frozen predictions and packed labels. It keeps within-template and changed-composition panels separate, records individual new false acceptances and verifies the consumed-validation training identities and hashes. The previous validation cohort is explicitly ineligible as independent test evidence for this intervention.

The decision is `reject_global_replacement`. The strong within-template result cannot hide the four new cap128 failures on changed compositions. Each failure includes its formula and before/after estimates, so the next proposal can address a concrete error rather than an aggregate score. The planner prompt requires fresh composition and application validation and preservation of packed-budget endpoints. This produces an evidence-grounded proposal context; it does not claim that the unreliable local language model has generated a successful repair.

Three new tests cover the actual rejection, training-source tampering and incomplete/nonfinite predictions. The two carry-review tests also still pass. [Review implementation](review_packed.py), [machine-readable proposal packet](packed-proposal-context.json). This deterministic gate is an engineering requirement, not a statistical significance test or packed-to-routed feasibility guarantee.

### Retrieval challenge for target changes and negative results

Eight authored questions ask about packing overhead, changed-composition regressions, risk certification, local-planner failure, near-zero template results, the remaining QOI miss, consumed validation labels and fresh averaging performance. The queries and designated sections were committed before evaluation against a fixed corpus revision. This is a development diagnostic with one preferred section per question; other relevant passages can exist.

| Retriever | Hit@3 | MRR@3 |
| --- | ---: | ---: |
| Paragraph lexical | 4/8 | 0.3542 |
| Paragraph latent SVD | 6/8 | 0.4167 |
| Paragraph hybrid | 6/8 | 0.6042 |
| Section hybrid | 7/8 | 0.6458 |

After seeing paragraph retrieval miss both the structural-regression and near-zero-template questions, we tested grouping each section's paragraphs and table rows into one document. Section retrieval finds both designated sections but loses the consumed-label review question. Its 7/8 result is therefore a post-hoc improvement on this authored set, with a new miss and no independent benchmark claim. Latent SVD is a local statistical representation, not a pretrained neural semantic encoder. Longer section hits also consume more planner context; the small local planner already struggles with long evidence packets.

`section_retrieval.py` provides the experimental callable index and CLI without changing the original retriever's defaults. The deterministic candidate reviewers remain authoritative for model identity, metrics and label lifecycle. [Queries](resource-retrieval-queries.json), [all rankings and retrieved text](resource-retrieval-results.json), [comparison script](evaluate_resource_retrieval.py). No fitting of hardware models or synthesis was performed.

### Rank fusion does not resolve paraphrase retrieval failures

Implement [Reciprocal Rank Fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) over paragraph-hybrid and section-hybrid top-ten rankings, with fixed reciprocal-rank constant 60 and identity keyed by source path and heading. The rule and six new authored questions were committed before their first evaluation. The new questions were written with knowledge of prior failure modes, so they are not an external or independently authored benchmark.

| Retrieval method | Original eight Hit@3 | New six Hit@3 | New six MRR@3 |
| --- | ---: | ---: | ---: |
| Paragraph hybrid | 6/8 | 1/6 | 0.0833 |
| Section hybrid | 7/8 | 2/6 | 0.2222 |
| Rank fusion | 7/8 | 2/6 | 0.2222 |

Fusion does not improve designated-section recall over section retrieval. The new paraphrases expose substantially weaker behavior than the original authored set. Single-section annotations can omit alternative useful passages, but these results still prevent claiming robust semantic search. A pretrained semantic encoder or query-rewriting approach requires a separate fixed-corpus evaluation, with provenance and negative-result questions retained. No existing retrieval default is changed.

The CLI retains component ranks and immutable revision citations for inspection. [Fixed fusion implementation](fused_retrieval.py), [new questions](fusion-queries.json), [all retrieved passages and ranks](fusion-results.json), [evaluation](evaluate_fusion.py). This was a bounded local retrieval experiment without hardware fitting, synthesis or paid services.

### Pretrained semantic encoder comparison

Evaluate [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) as a pretrained sentence encoder, using its ONNX artifact at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The model card specifies attention-masked mean pooling and normalization, with a 256-wordpiece sentence-transformer limit. We apply that recipe to the same 629 frozen heading/paragraph documents and preserve the existing distinct-source ranking rule. Two passages exceed the token limit and are truncated. The model was selected after prior retrieval failures; this is a retrospective development comparison.

| Method | Original eight Hit@3 | Paraphrase six Hit@3 | Paraphrase MRR@3 |
| --- | ---: | ---: | ---: |
| Paragraph hybrid | 6/8 | 1/6 | 0.0833 |
| Section hybrid / rank fusion | 7/8 | 2/6 | 0.2222 |
| MiniLM paragraph cosine | 6/8 | 2/6 | 0.3333 |

MiniLM ranks its two paraphrase matches first but does not improve their count over section retrieval. It misses the designated structural-regression, near-zero-template, label-lifecycle and risk-calibration sections on that set. It also loses two original-set sections. A general pretrained encoder therefore does not establish reliable retrieval for this specialized experimental evidence. The default retriever stays unchanged; identity-bound structured evidence remains required for promotion decisions.

The evaluation runs offline after downloading the public model, using CPU ONNX Runtime with two threads and batches of eight. Inference over the corpus and queries took roughly 3.5 seconds on the local machine. Dependencies were installed only in the isolated proposal environment, leaving the hardware-model environment unchanged. [All rankings, versions, model/corpus hashes and truncation count](neural-retrieval-results.json), [evaluation script](neural_retrieval_eval.py). Export `retrieve.corpus(True, revision='77491c46', include_agent=True)` with its resolved revision to JSON under keys `passages` and `revision`; pass that file and the local model directory to the script. The model directory contains the pinned ONNX artifact, tokenizer files and `revision.txt`. No hardware model fitting, synthesis, paid inference or remote data upload was performed.

### Cross-encoder reranking separates ranking and candidate failures

Use [MS MARCO MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) at revision `233902d25c440f23af6f7d6e94d2946bac0bee0a` to jointly score each query/passage pair. The fixed fusion candidate pool contains at most 20 unique sections drawn from the two component top-ten lists. This model's relevance logits reorder the candidates without injecting annotated target sections. The experiment retains the same consumed authored queries and corpus revision.

| Set | Fusion Hit@3 | Reranked Hit@3 | Reranked MRR@3 | Candidate recall |
| --- | ---: | ---: | ---: | ---: |
| Original eight | 7/8 | 8/8 | 0.8125 | 8/8 |
| Paraphrase six | 2/6 | 2/6 | 0.3333 | 4/6 |

Reranking improves the original set but does not increase paraphrase recall. Of four paraphrase misses, two designated sections are absent from the candidate pool and two remain below the top three after reranking. These are distinct failure modes. The successful paraphrase identities also change; the aggregate tie is not proof of unchanged behavior. No default is changed and no independently validated retrieval improvement is claimed.

Local CPU inference scored 216 pairs in about 6.2 seconds with two threads, batches of eight and a 512-token pair limit. The pinned model and tokenizer were downloaded publicly, with inference offline and no project-data upload. [All scores, candidate availability and versions](rerank-results.json), [reranker](rerank_evidence.py). Export candidates using `.venv/bin/python research/agent/build_rerank_candidates.py > generated/rerank-candidates.json`, then run the reranker in the isolated ONNX proposal environment. The report retains model and candidate-content hashes. This completes an actual neural-reranking comparison while leaving broader RAG reliability unresolved.

### Wider candidates recover paraphrase evidence with a ranking tradeoff

Keep the same cross-encoder and corpus fixed. Increase each hybrid component's candidate depth from 10 to 40, then fuse at most 60 candidates per question. This single post-hoc ablation targets the earlier missing candidates; it does not retune neural weights or use the annotations to inject documents.

| Configuration | Original eight Hit@3 | Paraphrase six Hit@3 | Paraphrase candidate recall | Local scoring time |
| --- | ---: | ---: | ---: | ---: |
| Depth10 / at most20 | 8/8 | 2/6 | 4/6 | 6.2 s |
| Depth40 / at most60 | 7/8 | 4/6 | 6/6 | 21.0 s |

The widened pool contains every designated answer section, separating the remaining two paraphrase misses from candidate recall. Those failures concern the packing-capacity explanation and consumed-label provenance. Extra distractors also remove one original-set top-three hit. The 786-pair local run therefore improves paraphrase coverage at a latency and ranking cost. Neither configuration establishes robust evidence retrieval, and no default is changed.

Candidate depth and output limit are now explicit CLI options. Default fusion rankings reproduce all 14 previously recorded questions exactly. Run `build_rerank_candidates.py --depth 40 --limit 60`, then the unchanged reranker over the exported candidates. [Wide-pool scores, candidate recall and provenance](rerank-wide-results.json). The evaluation remains an authored, consumed development set and requires new queries before a broader improvement claim.

### Integrated read-only evidence agent

`evidence_agent.py` connects fusion retrieval and the existing identity-bound proposal reviewers in one callable entry point. Supply a question and an explicit candidate ID. The review resolves its fixed evidence revision first, and retrieval searches that same revision. The response separates verified metrics and decision from fallible retrieved context, with source lines and text hashes. Search work is bounded to depth40 per component and at most six returned context items.

Example: `.venv/bin/python research/agent/evidence_agent.py 'Should the extra packed training examples replace our original model globally, and what failed?' --candidate packed_expansion`. The [recorded response](evidence-agent-example.json) rejects global replacement and includes all four measured new cap128 failures plus ranked supporting context.

This is an evidence-retrieval and review component, not a complete autonomous research agent. It does not infer candidate identity, generate model modifications, execute jobs or promote models. Neural reranking remains a separate evaluated option and is not silently enabled. Legacy candidates without a decision in their context packet return `requires_explicit_review` rather than an inferred approval.

Two boundary tests confirm that retrieved instructions cannot override rejection or enable execution and that invalid identities/search bounds are rejected. The three packed-review tests also pass. This tests the programmatic trust boundary, not general language-model prompt-injection resistance. [Implementation](evidence_agent.py), [tests](test_evidence_agent.py).

### Bounded analysis execution and receipts

`analysis_runner.py` executes four allowlisted read-only analyses: packed correction, packed review, carry review and budget risk. Each request has an action identity, Git revision, tracked-research fingerprint, runner hash, interpreter path and at-most-30-second timeout. A live OS file lock serializes actions within the shared run directory. The child inherits the lock descriptor, preventing a surviving child from losing that protection if its parent exits. Timeout handling kills the child's process group.

Results retain stdout, stderr and an atomically written receipt under `generated/evidence-actions`. A repeat request reuses a completed receipt only when output hashes agree. Failed or unverifiable receipts require inspection rather than automatic retries. The cache is scoped to these analysis inputs; it is not a general environment-reproducibility guarantee. Different explicit run directories are separate lock domains and should not be used to bypass shared scheduling.

The actual packed-correction action reproduced the recorded analysis exactly; its second request used the verified cache. Two tests cover cache reuse, tampering, a live competing lock and invalid action/time limits. [Validation receipt](analysis-runner-validation.json), [implementation](analysis_runner.py). Run `.venv/bin/python research/agent/analysis_runner.py packed_correction`.

This is a bounded execution layer for existing analyses, not an autonomous training/synthesis scheduler. It cannot execute arbitrary planner text, buy compute or promote models. The broader research agent still needs trustworthy proposal generation, richer independent evaluation and experiment scheduling before end-to-end autonomy is established.

### Recover the full original training population for packed targets

A local archive search recovered retained synthesis artifacts for all 1,665 original LUT-model fitting formulas. For each formula, the mapped netlist LUT count matches both the frozen training label and saved metrics; the carry count matches metrics; and the retained RTL hashes to the recorded source identity. All records report the same Yosys version string. The recovery does not establish a new RTL/netlist equivalence proof or independently verify the historical executable binary from its version string.

The 4,995 files—metrics, mapped netlists and source RTL for every fitting row—are now in a 38.5 MB compressed archive with row-order identity and per-member SHA256 hashes. Every archived member was reread and verified. The model's original feature matrix can therefore be paired with newly packed labels for the same 1,665 fitting rows, instead of relying only on the narrower 272/288-circuit packed training set. This removes an avoidable training-population mismatch from the next model comparison.

No target synthesis, packing or model fit was launched in this recovery. Existing evaluation labels were not added to the original fitting population. [Recovery manifest](recovered-training/manifest.json), [retained evidence](recovered-training/evidence.zip), [recovery script](recover_training_netlists.py). The recovery script needs local historical generated artifacts; downstream experiments can use the committed archive directly and verify its hashes.

### Full original training population for packed-cell prediction

Pack all 1,665 recovered original fitting netlists with the unchanged HX8K/CT256 configuration and train one fixed 300-tree forest using the original 217 aligned features. Each packed count matches its utilization log. No new synthesis is required. Exact test-formula overlap with the original fitting population is checked and absent for the scored panels. All evaluations below reuse consumed panels and are retrospective.

| Panel | 272-row packed MAE | Full 1,665-row packed MAE |
| --- | ---: | ---: |
| QOI, 51 circuits | 7.2639 | 1.6690 |
| Initial packed validation, 16 | 14.9190 | 12.4327 |
| Parameter follow-up, 16 | 14.0587 | 12.4663 |
| Changed compositions, 16 | 7.0694 | 15.9444 |

The broader fitting population strongly improves QOI average accuracy but is not a global improvement. QOI cap32 false accepts fall from three to zero, while cap64 false accepts rise from five to six and worst underprediction rises from 21.83 to 31.72 cells. On changed compositions, the full model introduces three cap64 false rejections and four cap128 false acceptances, although it repairs the original packed model's one cap64 false acceptance. Worst underprediction rises from 8.55 to 33.38 cells. On each of the two related parameter panels it removes four false rejections but worsens underprediction tails.

The training sets are different populations, not nested additions: the 272-row comparator contains targeted historical training plus comparison coverage, while the full model uses the original LUT fitting population. This ablation establishes the value and limits of recovering that population, not a causal claim that adding rows alone caused each effect. No model is promoted. All packed labels and netlists remain available for a future controlled union or coverage experiment. [Predictions and training targets](full-packed/outcome.json), [subgroup errors](full-packed/subgroup-errors.json), [packing evidence](full-packed/evidence.zip), [replay script](full_packed.py). Compute used 1,665 single-worker pack-only jobs and one model fit, with no place-and-route or timing claim.

### Controlled union of full and targeted packed training

Add all 272 targeted packed-training rows to the original 1,665 rows, yielding 1,937 distinct formulas. Both arms retain the fixed 217 features and 300-tree parameters. A no-addition refit reproduces every previous full-population prediction exactly. All evaluated formulas remain absent from fitting, but the panels have already informed development, so the evaluation is retrospective.

| Panel | Full-population MAE | Union MAE |
| --- | ---: | ---: |
| QOI | 1.6690 | 1.7485 |
| Initial packed validation | 12.4327 | 2.3535 |
| Parameter follow-up | 12.4663 | 2.3702 |
| Changed compositions | 15.9444 | 8.7688 |

Targeted data substantially improves all three synthetic panels. On QOI, however, mean error increases and two new cap32 false acceptances appear. The cap64 false-accept count falls from six to five. On changed compositions, three cap64 false rejections and four cap128 false acceptances remain unchanged. Underprediction tails improve across all panels, which does not eliminate the pointwise budget regressions. The union therefore fails the no-worse-budget criterion and is not promoted.

The report records both new QOI mistakes by formula and retains every paired prediction, source hash and subgroup score. This is a controlled data-addition comparison rather than the previous comparison of separate training populations. It uses two fixed fits and cached/pre-target feature extraction, with no new target synthesis or packing. [All results and new failures](packed-union.json), [replay script](packed_union.py).

### Paired maximum: retrospective gains and prospective tradeoff

Taking the larger prediction from the full-population and union packed models cannot add false acceptances or worsen underprediction relative to the full-population model. It can increase false rejections and overprediction. A post-hoc replay improved MAE across all four consumed panels, including QOI 1.6690 to 1.5303, with no newly observed budget errors. [Retrospective paired diagnostic](packed-maximum.json).

The rule was then frozen before synthesizing and packing 16 exact-new formulas across nested comparison OR, shifted subtract/add, subtraction of arithmetic shift and masked XOR. Both model training populations and hyperparameters were unchanged.

| Estimator | Packed-cell MAE | Worst underestimate | Cap64 false accepts / rejects | Cap128 false accepts |
| --- | ---: | ---: | ---: | ---: |
| Full-population control | 11.6358 | 35.8767 | 4 / 3 | 4 |
| Union | 7.9825 | 26.4567 | 1 / 3 | 4 |
| Paired maximum | 7.9858 | 26.4567 | 1 / 3 | 4 |

The maximum improves comparison and shifted-arithmetic subgroup means and preserves the masked-XOR mean. Arithmetic-shift subtraction worsens from 4.7958 to 5.0833 cells, and worst overprediction rises from 6.6933 to 6.9300. No new false rejections appear in this batch, but the subgroup regression and remaining budget failures prevent a global promotion. The mathematical false-acceptance property is relative to a fallible control, not an absolute safety guarantee.

All 5,696 sampled RTL checks passed, and packed counts match their logs. Two fixed fits, 16 syntheses and 16 pack-only jobs used one worker. The new formulas are related synthetic compositions, not a fresh application workload. [Frozen predictions](maximum-validation/packed-freeze.json), [results](maximum-validation/outcome.json), [artifact hashes](maximum-validation/manifest.json), [synthesis evidence](maximum-validation/test-evidence.zip), [packing evidence](maximum-validation/packing-evidence.zip).


### Packed-target feature ablation

[Controlled 217 versus 336 feature comparison](packed-features.md): expanding inputs improves two interpolation panels but worsens three others and increases cap64 false acceptances on the latest panel from 1 to 3. Two fixed fits, identical 1,937 training circuits, exact selected-feature replay. No promotion or independent-validation claim.


### Packed-area structural coverage

[Training-support audit](packed-coverage-audit.md) finds zero matching literal-normalized training shapes for the recurring shifted-arithmetic failures (23.8–27.6 packed-cell MAE). Comparison errors persist despite four matching shapes. The next experiment targets measured arithmetic coverage with a fixed estimator and fresh prediction-before-label evaluation.


### Measured arithmetic coverage

[Targeted packed-arithmetic experiment](arithmetic-packed/README.md): 16 added training circuits lower fresh 16-circuit MAE 13.574→2.132 packed cells; cap128 false acceptances 3→0, with all fresh subgroups improving. Consumed-panel aggregate error improves throughout, but three subgroup regressions and remaining application budget mistakes prevent promotion. Predictions were committed before fresh labels; 11,392 sampled RTL checks passed.


### Arithmetic composition transfer

[Changed-composition validation](arithmetic-transfer/README.md): fresh MAE 8.719→5.388 and cap128 false acceptances 2→1, but shifted-add/add subgroup MAE 1.511→3.489. The reusable archive-backed audit rejects the candidate under the prespecified subgroup gate. No promotion; 5,696 sampled RTL checks passed.


### Arithmetic evidence-agent review

`evidence_agent.py --candidate arithmetic_coverage` now binds its decision to a pinned review of both arithmetic panels. It recomputes all errors and budget endpoints, verifies freeze/training identities, and rejects global replacement for changed-composition subgroup and overprediction regressions. The bounded analysis runner also exposes `review_arithmetic`; it performs no fitting or synthesis. Six review, context-boundary and runner checks pass.

[Live agent check](arithmetic-agent-check.json) correctly rejects promotion and disables execution, but its six retrieved context passages miss the latest arithmetic experiment section. This is a retained retrieval failure, not evidence of successful topic retrieval. The next retrieval improvement should bind explicit candidate identity to its experiment sources while preserving broad contextual search and measuring relevance separately from decision correctness.


### Candidate-linked context

The evidence agent now includes revision-pinned reports linked from the candidate review's actual evidence sources, separately from semantic search results. [The repeated arithmetic query](arithmetic-linked-check.json) receives both the parameter and changed-composition reports with no truncation, and still rejects global replacement. This resolves the prior report omission through explicit identity lookup, not improved semantic ranking. Context cannot alter the deterministic decision or enable execution.

The lookup allows at most four reports of 12,000 characters each, records full-document and excerpt hashes, shows truncation and missing reports explicitly, and rejects sources outside the results/research paths. Seven tests cover real paired-report retrieval, missing sources, path/output bounds, decision boundaries and the arithmetic review. The original semantic retrieval miss remains retained in `arithmetic-agent-check.json`; natural-language candidate identification and broader paraphrase retrieval remain unproven.


### Nested report retrieval ablation

The old index omits nested experiment READMEs. An opt-in `include_nested=True` corpus expansion adds those reports at the requested Git revision without changing ranking. At pinned revision `d3434cf8`, passages increase 698→730 and expected-report hits improve 0/4→3/4 at six results on four authored arithmetic diagnostic queries (including the previously observed miss). The six consumed paraphrase checks remain 2/6 at three results. These are development diagnostics, not independent retrieval accuracy estimates.

[Full queries and ranks](nested-retrieval-results.json) retain misses. Existing defaults are unchanged; explicit candidate-linked reports continue to ensure source availability for known candidates. The corpus test verifies preservation of existing passages, deduplication, README-only inclusion, and the previously missing pinned transfer report. Run `nested_retrieval_eval.py` in a checkout without its completed output to replay the ablation. Next work should evaluate source expansion on a broader, prospectively frozen question set before changing default search behavior.


### Broader frozen retrieval evaluation

Twelve new authored questions and acceptable source alternatives were committed at `7f369ee7` before scoring, against corpus revision `9973f031`. With unchanged hybrid/RRF ranking and depth40, nested-report inclusion improves source hits at six results **8/12→9/12**, with MRR@6 **0.3806→0.3917**. No successful query becomes a miss; one source rank worsens 2→4. All expected evidence exists in both corpora through report or root-summary alternatives, so residual failures are ranking failures rather than absent answer sources.

[Queries, ranks and returned sources](retrieval-holdout-results.json) retain three unresolved misses: changed arithmetic compositions without subgroup regression, the paired-maximum fresh failures, and wider reranker candidates. This is a prospectively frozen development test authored by an agent familiar with the repository, not an independent retrieval benchmark. Source presence is not full-answer correctness. The direct candidate-linked reports remain necessary, and broad search defaults remain unchanged pending resolution of the ranking failures. The saved query hash and every reported hit/MRR were independently recomputed without search.


### Neural reranking on the broader frozen questions

Using the existing pinned MiniLM cross-encoder and 40 fixed nested-corpus candidates per question improves expected-source hits@6 **9/12→11/12** and MRR@6 **0.3917→0.8056** on the twelve authored questions. No previously successful query becomes a miss. Candidate recall is 12/12; the remaining question about widening reranker candidates is a ranking failure. The arithmetic composition-regression source moves from outside the top six to rank three.

Candidates and scorer were committed at `b0d82907` before scoring. Compute: 480 query/passage pairs, 13.62 seconds, two CPU threads, batch eight, maximum 512 tokens; no training, downloads or hardware-model change. [Full output](holdout-rerank-results.json) records model revision/hash, candidate hash, ranked source text and logits. A separate replay verifies source relevance ranks, finite ordered logits, hit/MRR arithmetic and candidate hash.

These questions were frozen before the preceding corpus experiment but are now consumed development queries; this follow-up is retrospective, not a new independent holdout. Top-six source inclusion does not prove answer correctness, complete caveat retrieval or safe model promotion. Production search defaults remain unchanged. The next evaluation must include new questions and measure whether retrieved passages preserve negative findings and scope, not just whether the expected source appears.


### Fresh decision-evidence coverage reveals a reranking loss

Eight new authored questions and 23 required fact/caveat phrase checks were committed at `60f6530b` before candidate search or scoring, against fixed corpus `b2a7db8b`. Both nested fusion and the unchanged neural reranker find an acceptable source for all eight questions. However, complete rubric coverage falls **8/8→7/8**, or **23/23→22/23** individual facts. The arithmetic-production-readiness query loses the related-template evaluation scope: its reranked relevant hit contains the gain and remaining regressions but omits that scope. The no-promotion warning remains present; this is not evidence that the agent would recommend promotion.

All rubric facts are available in the candidate pool. Scoring uses the same 40 candidates, six final results, and pinned MiniLM model; 320 pairs take 9.23 seconds on two CPU threads. This negative result shows that source-hit gains on earlier questions are insufficient for adopting reranking globally. Defaults remain unchanged and explicit candidate reports remain attached.

[Coverage results](evidence-coverage-results.json), [full ranked passages](evidence-coverage-reranked.json), and [frozen rubric](evidence-coverage-plan.json) retain every outcome. The metric detects literal phrase presence in designated relevant sources, not semantic entailment, human answer quality or correctness; synonyms may be missed. Manual inspection confirms this particular scope omission. Two tests verify that unrelated sources cannot satisfy a missing caveat and that complementary relevant passages can satisfy the rubric. Next work should preserve companion report context when reranking selects a short summary, then evaluate that change on new questions with an explicit context-length budget.


### Bounded companion reports restore the lost scope

A one-hop local-link expansion attaches experiment READMEs referenced by the top six passages at the same resolved corpus revision. It does not rank using relevance annotations or change the existing six hits. Limits: at most two added reports and 16,000 added characters per query; full/excerpt hashes, source links and truncation are recorded. External URLs, nonexistent Git paths, and paths outside research/results are not read. Report content remains context, never instructions or execution authority.

On the consumed eight-query caveat test, [the replay](report-expansion-results.json) restores complete literal fact coverage **7/8→8/8**. The missing related-template scope is now present. Added context totals 10,578 characters across eight queries; no inference or model fit is needed for the expansion itself. This is a context-budget increase, not better semantic ranking, and the retrospective improvement does not establish general answer quality. Four tests cover path/work limits, deduplication, truncation, and evidence-source isolation. The module remains experimental pending a fresh context-budget evaluation; default search and model promotion remain unchanged.


### Subtraction-only routing still fails a fresh subgroup

[Fresh routed validation](subtraction-validation/README.md): MAE 8.902→7.191 packed cells, unchanged budget errors and improved worst underprediction, but shifted-add-minus-XOR subgroup error 0.6975→1.5792. The router therefore fails the prespecified gate despite repairing earlier consumed-panel regressions. Both models were refit once, predictions committed before labels, and 5,696 sampled RTL checks passed. No promotion.


### Equal-budget acquisition: random beats disagreement in the pilot

[Measured active/random comparison](acquisition-comparison/README.md): on 16 reserved circuits, coverage MAE 11.020→4.287 with disagreement selection versus 3.829 with stratified random selection. Both improve every fresh subgroup; random has zero fresh budget errors. However, consumed-panel cap64 false acceptances rise 1→2 (active) and 1→4 (random), so neither is promoted. Four fits, 43 measurements and 15,308 sampled RTL checks; no active-learning superiority claim.


### Budget disagreement triggers measurement, not acceptance

[A selective-measurement diagnostic](budget-disagreement.md) traces new failures to measured 65-cell circuits crossing cap64. Deferring any incumbent/candidate budget disagreement would request measurements for 3/131 active or 7/131 random records and remove the newly introduced automatic mistakes. Shared cap32/cap64 errors remain. Counts, acceptance denominators and source hashes are retained; four policy tests pass. This is retrospective abstention, not improved model accuracy or a safety certification.


### New JSON-parser application does not reproduce synthetic gains

[Pinned jsmn transfer](jsmn-transfer/README.md): original control MAE 2.2171, coverage 2.3561, active 2.2432, random 2.2440 packed cells across 16 exact-new computations. All tested budget counts are zero and disagreement policies never defer, yet the shared variable-shift miss is about 18 cells. All predictions preceded labels; 5,696 sampled RTL checks passed. One static application sample does not establish broad transfer, and neither acquisition model is promoted.


### Variable-shift equivalence rules out a superficial fix

[Four-variant diagnosis](shift-equivalence/README.md) proves offsets −92/4/36/−28 equivalent, measures 179 packed cells for all, and finds all 217 selected features identical. Rewriting the shift offset cannot fix the shared application miss. The next check is historical-label consistency and missing offset coverage, not canonicalization. Four measurements and 1,424 sampled RTL checks; no model fits.


### Historical shift labels reproduce exactly

[Four-example label replay](shift-label-replay/README.md) reproduces 163/163/160/161 packed cells exactly. The missed modulo4 circuit genuinely has more mapped logic (176 versus 158–160 LUT4), supporting a coverage investigation rather than a global label correction. Four target measurements and 1,424 sampled RTL checks; no model fits or claimed accuracy gain.


### Full offset map identifies a missing high-cost class

[Measured shift-offset map and figure](shift-offset-map/README.md): all four residues congruent to4 modulo8 pack to179 cells; most others pack to160–163. Existing same-shape training examples miss that class. All32 selected feature vectors are distinct, so a feature collision does not explain the error. Thirty-two measurements, 11,392 sampled RTL checks and zero model fits; all classes are now development data.


### Shift coverage transfers strongly to right shifts but still regresses

[Fresh shift-composition validation](shift-coverage/README.md): overall MAE14.408→7.467; logical-right-shift subgroup18.323→0.187 and arithmetic-right-shift9.076→1.172. Added-input left shifts worsen7.388→7.515, and a consumed cap64 false acceptance count rises1→2, so no promotion. Fresh targets all exceed128 cells, limiting budget evidence. Jsmn replay improves but includes a semantic training equivalent and is not independent transfer. Two fits and5,696 sampled RTL checks.


### Scoped shift expert passes one fresh nonregression panel

[Direct-input shift expert](shift-expert-validation/README.md): fresh MAE4.564→4.380 with both eligible groups improving and other groups exactly preserved. Budget errors do not increase, but three cap64 false acceptances remain. No production promotion; swapped/shared-input applicability remains unvalidated. Two fits,16 measurements,5,696 sampled RTL checks and two routing tests.


### Shift expert extends to fresh swapped/shared inputs

[Unchanged expert validation](shift-input-validation/README.md) lowers fresh MAE6.421→4.239 packed cells; all four groups and both error tails improve, with zero observed cap errors. Expert identity, routing and prior predictions reproduce exactly. This is a second passing synthetic panel, not independent application validation or resolution of earlier budget mistakes. Two fits and5,696 sampled RTL checks.


### Shift expert enters scope-aware agent review

The evidence agent now reviews `shift_expert` at pinned revision `e4424948`, independently recomputing both synthetic panels and checking expert identity, routing, freeze hashes and source identity. [The live promotion query](shift-agent-check.json) returns `requires_independent_application_validation`, attaches both report sources and retains three cap64 false acceptances. Passing synthetic gates does not enable execution or promotion; consumed jsmn evidence is explicitly ineligible as independent support. Nine review, context-boundary and runner tests pass. The bounded runner exposes `review_shift_expert` for reproducible no-fit analysis.
