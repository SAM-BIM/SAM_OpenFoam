Study kind: pilot

| Mesh | Cells | h (mm) | y+ max | U_b (m/s) | D_h (mm) | dp/dx (m/s^2 /m) | f | f / Colebrook - 1 | drift | imbalance | iterations | clock (s) | mesh gates |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L1p00 | 52000 | 6.648 | 0.952 | 3.25950 | 124.615 | 1.15093 | 0.026999 | +0.1194 | 5.0e-04 | -8.8e-10 | 245 | 41 | PASS |
| L1p31 | 114244 | 5.117 | 0.780 | 3.25950 | 124.772 | 1.18519 | 0.027838 | +0.1545 | 5.1e-04 | -6.5e-10 | 339 | 220 | PASS |
| L1p71 | 255476 | 3.914 | 0.640 | 3.25950 | 124.867 | 1.17387 | 0.027593 | +0.1446 | 5.2e-05 | 5.3e-10 | 541 | 1001 | PASS |

Celik GCI on f: convergence oscillatory, r21 1.3073, r32 1.2993
Mesh validation: FAIL (per mesh True, ratios 1.3073/1.2993, drift/mesh change 0.0575 <= 0.1)

| WP1 gate | Value | Limit | Result |
|---|---|---|---|
| production_study | pilot | production | FAIL |
| mesh_validation | False | True | FAIL |
| f_vs_colebrook_fine | 0.1446 | 0.03 | FAIL |
| gci_fine_f | None | 0.02 | FAIL |
| yplus_max | 0.9522 | 1.5 | PASS |
| mass_imbalance | 8.786e-10 | 0.001 | PASS |
| gradient_drift | 0.0005106 | 0.001 | PASS |
| drift_vs_mesh_change | 0.05751 | 0.1 | PASS |
| refinement_ratio | 1.299 | 1.3 | FAIL |
WP1 acceptance: FAIL
- mesh validation failed: no Richardson extrapolation reported (see validation)
- pilot: not an acceptance run; acceptance is reported for the pipeline only
