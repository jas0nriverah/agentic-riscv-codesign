# Application applicability: no matches in two saved pools

The exact specialist covers **0/9 LZ4** and **0/41 xxHash** computations in the complete saved extraction pools. Its zero-error synthetic validation therefore provides no demonstrated accuracy gain for these two workloads.

| Saved workload pool | Total | Outside addition syntax | Addition with unmeasured constant | Eligible |
|---|---:|---:|---:|---:|
| LZ4 |9 |7 |2 |0 |
| xxHash |41 |37 |4 |0 |

These are static extracted-formula counts, not instruction-frequency weights, whole-application coverage or CPU-speedup estimates. The pinned inventories use RV32IM/O2 compilation and limited extraction; neither ELF was executed. Cross-pool duplicate formulas are not deduplicated, so do not describe the sum as50 independent circuits. Eligibility is checked before baseline feature support, making it an upper bound on actual wrapper use; with zero syntactic matches the actual count is also zero.

Every pool row, rejection reason, source revision and inventory hash is retained in `outcome.json`. One test exercises all reason categories, including disabled extrapolation and shift limits. No fresh extraction, synthesis, training or model changes occurred.

Decision: retain the specialist as a narrow validated component, but do not center application-improvement claims on it. Broader progress requires learning patterns present in complete workload pools and validating those patterns without selecting cases by favorable prediction errors. The two LZ4 addition computations and four xxHash addition computations remain outside the measured constant family; simply broadening the specialist's constant list would be unsupported.
