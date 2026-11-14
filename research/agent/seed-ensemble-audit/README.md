# Uniform count-model ensemble: mixed result

Averaging the three predeclared count-model seeds improves mixed arithmetic and synthetic-addition mean errors, but worsens xxHash, LZ4 and boundary means. Subgroup and tail regressions remain. All standard32/64/128 budget-error counts and supported cases stay unchanged. The ensemble is not promoted.

| Panel | Existing model MAE | Uniform ensemble MAE |
|---|---:|---:|
| Mixed arithmetic | 0.8244 | 0.7230 |
| xxHash | 2.2361 | 2.2598 |
| Synthetic addition | 0.4775 | 0.3489 |
| LZ4 | 0.1313 | 0.1774 |
| Boundary | 1.8614 | 1.8837 |

Units: packed ICESTORM_LC cells. Constants and composition are unchanged within floating-point precision. The three count forests use seeds2026111501/02/03 from the paired experiment; no seed or weight is selected using evaluation labels. This post-hoc development check uses equal weights on saved final predictions. It adds no fits or measurements, but serving the ensemble would evaluate192 residual trees rather than64. Actual inference latency was not measured.

Three tests cover averaging, cap equality, input immutability, abstentions and inconsistent/invalid inputs. Every subgroup's support and standard budget counts were independently compared. The artifact retains all subgroup/tail failures. This is reused-data evidence, not independent validation or proof of calibrated safety. The full three-model ensemble would require the unchanged linear base and routing as well as the saved residual forests.

Decision: do not spend reserved validation circuits on this candidate. The remaining problem is not resolved by this small variance-reduction step; synthesis-aware diagnosis and coverage remain more promising directions than choosing the best seed or reporting only the two improved panels.
