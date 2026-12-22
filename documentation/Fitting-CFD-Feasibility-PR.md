# PR record - fitting CFD feasibility prototype

Base: `sow/2026-Q4` (`02f0a6a`). Branch: `claude/fitting-cfd-feasibility`. Tracking issue:
https://github.com/SAM-BIM/SAM_OpenFoam/issues/7. **Validated content SHA: `c43b9ddaf3e91b2552a1bb7ca648eb73b7af2745`.** `8d0945c` then adds only a line-ending rule for the runner script. A record-only
commit follows. The PR description holds the PR number, final head and hosted checks. Merge needs owner approval
(AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status

Draft. The workflow works for round and rectangular elbows. **Accuracy is not proven.** These are screening runs: no
coefficient here may be used in the library or the solver. The WP1 production study was not run and stays on hold.

## Work

- `python/prototypes/fitting_cfd.py`: writes, bends and checks a case. blockMesh makes a straight duct, whose points are
  mapped onto the bend centreline, so one generator covers round (O-grid) and rectangular sections. Half model with a
  symmetry plane; the sudden expansion is a 5-degree wedge. Wall-resolved k-omega SST with the wall conditions of
  `samfoam.straight_pipe`; 40 D upstream, 45 D downstream; K_excess as in `documentation/K-Convention.md`.
- `python/prototypes/run_fitting_cfd.sh`: runs the whole chain in Docker, several cases at the same time.
- `documentation/fitting-feasibility-evidence/`: result, checkMesh log and solver-log tail per case.

No change to `samfoam`, the library, the schemas or the workflows.

## Results

| Fitting | Re | K_excess coarse | K_excess fine | Coarse, second-order k and omega | Reference |
| --- | --- | --- | --- | --- | --- |
| Round 90-degree elbow, D 125 mm, R/D = 1 | 26 876 | 0.3727 | 0.3994 | 0.3665 | 0.328, Ito dataset in draft PR 6 |
| Rectangular 90-degree elbow, 200 x 100 mm, R/W = 1 | 28 668 | 0.4881 | 0.4818 | 0.4725 | handbook table, value not committed (licensing) |
| Sudden expansion, 100 to 125 mm | 33 595 | 0.1511 | not run | not run | 0.1296 Borda-Carnot; 0.1652 with the CFD velocity profiles |

- **Round elbow:** 22 % above Ito, outside the provisional +/-10 % or +/-0.02 band. Not mesh-independent: K rose 7 %
  on refinement, away from the reference. The Ito dataset has not been checked against the original paper.
- **Rectangular elbow:** also high and outside the band. K changes 1 % with the mesh, but the straight-duct friction is
  9 % below Colebrook on the fine mesh. A linear eddy-viscosity model cannot produce corner secondary flow; that is a
  likely cause, not a tested one.
- **Sudden expansion:** between the flat-profile and profile-corrected values. One mesh. No acceptance band is set yet.
- **Not the cause of the high elbow values:** second-order convection of k and omega lowers K by 2-3 %; a separate
  static-pressure extraction agrees within 3 %; K varies by about 0.01 with the fit window.

## Run quality

- checkMesh "Mesh OK" on every case; mass imbalance below 0.0001 %.
- The four main elbow runs met their residual targets (p 5e-6; U, k, omega 1e-6: looser than `straight_pipe`).
- The expansion stopped at its 4000-iteration limit, with inlet pressure steady to 0.016 % over 50 iterations.
- Second-order runs were continued from the coarse fields for 250 iterations without a residual stop. Longer runs from
  scratch, stopped before writing fields, had the same inlet pressure to 5 digits. The script starts them from scratch.
- Wall y+ maximum is above the 1.5 gate on both coarse elbows (1.67, 1.55) and the expansion (3.31); fine elbows pass.
- Pressure solver: GAMG with GaussSeidel needed up to 1000 sweeps per iteration on these cells. PCG preconditioned with
  GAMG (DICGaussSeidel) needed 2-7 in a 30-iteration trial: 0.23 s against about 3.6 s per iteration, although the
  slower run was also sharing its cores. Consider it for the WP1 study in a separate PR.

## Validation (local, Windows 11, Docker Desktop, 24 cores)

```
cd python && python -m pytest -q                                          # 254 passed
PYTHON=<python with numpy> bash python/prototypes/run_fitting_cfd.sh round_c:4 rect_c:4
```

The second command, run from this branch, reproduced K_excess 0.3727 and 0.4881 in 52 s and 46 s of solve time. The
other results come from the same case definitions, run before the script was moved into the repository and re-extracted
with the committed script. Image `opencfd/openfoam-run:2606`, pulled from Docker Hub by the digest already recorded
(`sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb`).

## Limits and open points

- No unit tests for the prototype: it needs numpy, which the package and its CI do not install.
- No third mesh, so no GCI. No tees, reducers, mitred or vaned elbows, and nothing below Re 26 000.
- Full fields and a PDF summary are machine-local in `runs/fitting_feasibility/` (git-ignored). The PDF contains a value
  derived from a licensed table and must not be committed.

## Next step

Owner decides whether the workflow is accepted as a proof of concept. Then, in a separate session: a third mesh, a
turbulence-model comparison and a check of Ito against the original. Test a tee only if the round elbow comes within
10 %. The duct network stream continues independently with M1 (persistence prototype, SAM).
