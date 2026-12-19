# WP1 increment 1 - v2606 low-Re wall boundary conditions - PR record

Phase 4 plan WP1 item 1 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, merged `bf704a68`). Base:
`sow/2026-Q4` (`086d9fa`). Branch: `claude/wp1-lowre-wall-bcs`. Validated content SHA:
`b3f716bbf75e9a34a3f52687c1920fed84bcdc6e`. Record-only commits follow; the final PR head and hosted checks are in the
PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status
Ready for review. WP1 item 1 is done: the wall-resolved BC set is confirmed against the v2606 sources and checked on a
real v2606 run. WP1 items 2-7 (three-mesh study, GCI, run times) are **not started**; they follow in a later PR on
this work package once this one is reviewed.

## Work
- `python/samfoam/straight_pipe.py`: `PipeCase.wall_treatment` (`"wall_functions"` default, PR #1 set unchanged;
  `"wall_resolved"`) and `max_wall_growth` (1.25); `WALL_BCS` table; preset `PipeCase.mvp_wall_resolved()` (D =
  0.125 m, U = 3.2595 m/s, target y+ 0.5, 30 radial cells); for wall-resolved meshes the first-cell height is divided
  by `mesh_level`, so refinement covers the wall layer as well; `wall_growth_ratio()`; validation (wall-resolved: y+
  <= 1 and growth <= 1.25; wall functions: y+ >= 30; unknown treatment rejected).
- `python/samfoam/foam.py`: ASCII readers `read_scalar_field` (uniform and nonuniform internal and patch values),
  `read_patches`, `read_owner`; `run_script` (any script in the case's container; `run` uses it for `./Allrun`).
- `python/samfoam/verify_wall_bcs.py` (new): `write | run | check | all` CLI; `check` tests k = 0 and nut = 0 on the
  wall, y+_k < yPlusLam in every wall cell, and omega_P = 6 nu / (beta1 y^2) to 2 % using the `checkMesh` wall
  distance; writes `samfoam_wall_bc_check.json`, exits 1 on failure.
- `documentation/WP1-LowRe-Wall-BCs-Verification.md`: chosen set and why, v2606 source citations (file and line),
  runtime results, negative control, comparison with the tutorial set, limits.
- `documentation/wp1-evidence/wall-bc-smoke/`: small evidence files (manifests, results, check JSON, logs and log
  tails, `boundaryField` blocks). No fields.
- Tests: `python/tests/test_straight_pipe.py` (BCs per mode, first-cell scaling per mode, preset, validation guards);
  `python/tests/test_foam_readers.py` (new: readers on a synthetic case, yPlusLam 11.53, `check` pass, wrong omega,
  non-zero wall k, log-branch detection).

## Decisions and assumptions
- Wall-resolved set: k `fixedValue 0`; omega `omegaWallFunction` with `blending stepwise` (the v2606 default, written
  explicitly); nut `nutLowReWallFunction`. Within the options plan WP1 item 1 allows.
- `kqRWallFunction` rejected for resolved walls (zero gradient; its header says it is not a wall-function condition).
- The official `turbulentFlatPlate` tutorial's `blended true` is not read by v2606 and is silently ignored; not copied.
- Growth cap 1.25 and target y+ 0.5 at mesh level 1 are generator defaults, not owner decisions; y+ <= 1 is the plan's
  gate.

## Validation
| Check | Where | Result |
|---|---|---|
| `cd python && python -m pytest -q` | local, working tree | PASS, 106 passed |
| Same, clean `git archive b3f716b` export, fresh venv, `pip install "python[test]"` | local | PASS, 106 passed |
| v2606 source review (tarball sha256 in the verification document) | local | done, see the verification document |
| `python -m samfoam.verify_wall_bcs all runs/wr_smoke --mode docker` | local Docker, `opencfd/openfoam-run:2606` | PASS: 52 000 cells, 238 iterations, 76.9 s on 1 core, y+ 0.374-0.952, k and nut wall max 0, y+_k max 0.0133, omega ratio 1 +- 3e-10 |
| Negative control (omega x 1.05, wall k 1e-6) | local | FAIL as intended, exit 1 |
| Tutorial-style BC set, same mesh | local Docker | f 0.0271034 vs 0.0271028 (0.002 %) |
| Hosted checks | GitHub | see the PR description |

Not physics evidence: the smoke case is a 10 D developing pipe; its f is +12.5 % above smooth Colebrook, as expected
with planes at 4-8 D. The developed-flow comparison is WP1 items 2-6.

Reproduce (needs Docker and the image; the run directory `runs/` is git-ignored and machine-local):
```
cd python && pip install -e ".[test]"
python -m samfoam.verify_wall_bcs all ../runs/wr_smoke --mode docker
```

## Risks and open items
- Cost of the three-mesh study, from the generator at the MVP point with L = 60 D: about 0.62 M, 1.37 M and 3.05 M
  cells (mesh levels 1, 1.3, 1.69; growth 1.151, 1.114, 1.085). Measured on the smoke case: 52 000 cells, 77 s on
  1 core for 238 iterations; the study meshes are 12-59 times larger and will need more iterations. Where to run it
  (this container on its available cores, or the owner's machine) is an owner choice.
- Open actions carried, not resolved here: the published elbow reference selection (owner, licensed copies,
  `documentation/Reference-Selection-Criteria.md`); the sudden-expansion acceptance band, fixed before WP2 results.

## Next step
Owner review of this PR. After merge: WP1 items 2-7 on a new branch, i.e. the three-mesh wall-resolved study at the MVP
point (planes at 30-55 D with a linear fit, per-mesh geometry, bulk velocity and mass imbalance, GCI per Celik et al.
2008, measured run times).
