# The math behind ISAForge’s build decisions

## Optimize verified program time under two budgets

Let $A_0$ be the stock CPU’s mapped LUT4 count and $A_i$ the count for the CPU with singleton instruction $i$. The engineering budget $L$ applies to the integrated difference $a_i=A_i-A_0$. Let $C_0,C_i$ be measured cycles for the same program window and $f_0,f_i$ the medians across the ten routed clocks for each core. For cycles and MHz, elapsed microseconds equal $C/f$. The repository caps frequency credit at the stock clock. Its timing-adjusted score is

$$S_i=\frac{C_0}{C_i}\min\left(1,\frac{f_i}{f_0}\right).$$

A policy with $B$ builds chooses a sequence of attempts $Q_B$ with at most $B$ entries. At each step it sees pre-build evidence and its own earlier observations. Failed or over-budget attempts consume a slot. Stock has zero added area and score 1. The policy's verified endpoint and shortlist oracle are

$$V(Q_B,L)=\max\left(\{1\}\cup\{S_i:i\in Q_B,\ i\text{ verified},\ a_i\le L\}\right),\qquad
V^*(L)=V(\text{entire measured shortlist},L).$$

The opportunity gap is $V^*(L)-V(Q_B,L)$. The primary archive replay evaluates $L\in\{100,250,500,750\}$ and $B\in\{1,3\}$. An empty eligible pool returns stock. [Per-decision replay](../results/pace-hardware-selection/README.md)

## From a program trace to a cycle estimate

For proved non-overlapping replacements at sites $s$, let $n_s$ count timed executions, and let $t_s$ and $t'_s$ be the stock and custom service costs in cycles. The pre-build estimate is

$$\widehat C_i=C_0-\sum_s n_s(t_s-t'_s).$$

In four-column matmult both operands were proved to fit signed 16 bits for 368,000 multiplies. Sequential stock MUL cost 40 cycles and the custom PCPI instruction cost 21. The prediction $21{,}012{,}342-368{,}000(40-21)=14{,}020{,}342$ matched simulation. Both consume one architectural instruction per multiply. A ranking based only on retirements misses these 6,992,000 saved cycles. [Stock proofs and policy comparison](../results/cpu-node-pace/narrow-multiply/stock-selection.md)

Dedicated carry cost $2{,}593-2{,}439=154$ additional integrated LUT4. Substituting the measured values yields $(21{,}012{,}342/14{,}020{,}342)(61.975151/62.915932)=1.47629$. The earlier software improvement gives $26{,}300{,}272/21{,}012{,}342=1.25166$. Their product is **1.84782× over the original program**. For H.264, the same area and clock ratio yield $(203{,}300/200{,}792)(61.975151/62.915932)=0.99735$. The best feasible score is therefore 1. [Measured outcomes](../results/cpu-node-pace/hard-carry/policy-outcomes.json)

## How the learned area estimate affects the next build

The base ExtraTrees regressor averages 300 tree outputs on a 217-feature circuit descriptor $x$, giving a point prediction $\widehat A_{\mathrm{iso}}(x)=\sum_{j=1}^{300}T_j(x)/300$ for isolated LUT4. A simple integrated screen adds a held-out median integration offset to that point. In the shared serial experiment, the joint screen instead started from the standalone **measurement** of 136 LUT4 and added a 45-LUT4 reserve, predicting +181 against a measured +170. A formula can have several physical implementations with different costs and clocks. [Model](model.md) · [Shared screen inputs](../results/cpu-node-pace/narrow-multiply/shared-decision.json)

The retrospective uncertainty policy uses paired observations from other programs' distinct cores. For calibration sample $j$, let $r_j$ be measured integrated delta minus predicted isolated area, and $q_j$ its clamped clock ratio. For a candidate with an area forecast, set $a_{ij}=\widehat A_{\mathrm{iso},i}+r_j$. With no forecast, use sample $j$'s measured integrated delta. If $v$ is the best feasible score already observed, the average incremental benefit is

$$I_i=\frac1m\sum_{j=1}^m \mathbf 1[a_{ij}\le L]\max\left(0,\frac{C_0}{\widehat C_i}q_j-v\right).$$

Request the largest positive $I_i$, apply the predeclared tie order, and stop when no candidate has positive improvement or the budget is spent. Calibration excludes the evaluation program’s formulas and build identities. The empirical rule and a simpler point-budget rule reached the same endpoints at the four published caps. [Acquisition protocol and interval failures](../results/cpu-node-pace/build-acquisition/README.md)

## Why the FPGA implementation matters

In a binary adder, the next carry is the majority of the two input bits and carry-in, $c_{k+1}=(a_k b_k)\lor(a_k c_k)\lor(b_k c_k)$. A dedicated iCE40 carry implements the same Boolean function as the original carry LUT. Substituting 16 such cells preserved the sum, handshake and simulated cycles while reducing the median critical path from **21.980 ns to 16.136 ns**. Routed frequency in MHz is approximately $1000/d_{\mathrm{ns}}$. [Equivalence evidence](../results/cpu-node-pace/shared-serial-measurement/development/hard-carry.json) · [Timing paths](../results/cpu-node-pace/hard-carry/physical.json)

The radix-4 Booth prototype processes two multiplier bits per iteration. With $b_{-1}=0$, form $d_k=-2b_{2k+1}+b_{2k}+b_{2k-1}$, so $d_k\in\{-2,-1,0,1,2\}$. A signed 16-bit multiplier is $Y=\sum_{k=0}^{7}4^k d_k$. Each step adds or subtracts zero, one or two copies of the multiplicand and shifts by two. Eight iterations replace sixteen. At a modeled 13-cycle service, matmult projects to $21{,}012{,}342-368{,}000(40-13)=11{,}076{,}342$ cycles. For target speedup $S$, the candidate must reach $f_i\ge S f_0\widehat C_i/C_0$ and have sufficient cycle savings to meet the target under the frequency clamp. For $S=1.8$, this gives **59.70 MHz for matmult and 62.50 MHz for EDN**. These are required frequencies awaiting integrated measurement. [Prototype and projections](../results/cpu-node-pace/hard-carry/booth/isolated.json)

## How to summarize speedups

Choose the fastest verified feasible implementation **within each program**, including stock. For the resulting positive ratios $S_p$, report the maximum, the median, the arithmetic mean $\sum_p S_p/n$, and the geometric mean $(\prod_p S_p)^{1/n}$. These describe different properties of the same cohort. The maximum answers how fast the best case ran; the median gives the middle program; the geometric mean summarizes multiplicative gains. If the engineering question is total time for one run of each workload, use $\sum_p t_{0,p}/\sum_p t_{i,p}$ and specify the workload mix. A 1.4763× speedup implies a time reduction of $1-1/1.4763=32.26\%$. [Computed statistics and denominators](../results/cpu-node-pace/final-speedups/)
