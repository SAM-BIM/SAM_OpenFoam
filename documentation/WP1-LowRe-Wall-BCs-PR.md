# WP1 increment 1 - v2606 low-Re wall boundary conditions and local mesh-study driver - PR record

Phase 4 plan WP1 item 1 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, merged `bf704a68`). Base:
`sow/2026-Q4` (`086d9fa`). Branch: `claude/wp1-lowre-wall-bcs`. PR: #4. Validated content SHA (revision 2, after
review 1): `277d9fbab588f203b401c2061395b1077f716df0`; revision 1 was `b3f716bb`. Record-only commits follow; the final
PR head and hosted checks are in the PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status
Revision 2 ready for review. WP1 item 1 is done: the wall-resolved BC set is confirmed against the v2606 sources and
checked on a real v2606 run. Review 1 is addressed (section "Review log"). The three-mesh study (WP1 items 2-7) is
**prepared for local execution, not run**. Its driver, tests, guide and a pipeline pilot are in this PR. Running the
study is the owner's, on a workstation (owner decision: keep Python, run locally).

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

## Revision 2 (review 1)
- **Verifier data checks.** `verify_wall_bcs.check` raises `FieldDataError` (CLI: FAIL, exit 1, reason in the JSON)
  in these cases:
  - nan or inf anywhere in k, omega, nut or wallDistance, internal or on the wall;
  - a cell list whose length differs from the mesh `nCells` (from the owner note, else max(owner) + 1);
  - a wall list whose length differs from the patch faces;
  - an owner list inconsistent with the note;
  - a missing wall entry or value;
  - a non-positive wall distance in a wall cell;
  - a non-finite or non-positive nu.
- **Reader checks.** The `foam` readers refuse binary fields, unterminated lists and count mismatches.
- **Regression tests.** 25 new cases in `python/tests/test_foam_readers.py`. Against the revision-1 verifier, 21 of
  them fail; with the fix, all pass.
- **Study driver.** `python/samfoam/mesh_study.py` provides `plan | write | run | check | all | collect`, plus
  `--pilot`, `--cores`, `--mode` and `--force`:
  - levels 1, 1.31, 1.71, giving 624 000, 1 381 913 and 3 084 497 cells, with achieved h ratios 1.303 and 1.306;
    `write` refuses r < 1.3 (it warns only for the pilot);
  - planes at 30-55 D with a least-squares line, and inlet/outlet flux;
  - section area against the inscribed polygon, perimeter and D_h;
  - U_b from the flux, and mass imbalance;
  - f on D_h and U_b (the basis is stated, and the nominal-D value is also given);
  - drift, log values, timing, and the wall-BC check per mesh;
  - Celik GCI on f and dp/dz;
  - resumable runs.
- **Generator.** `straight_pipe` gains `sample_planes_d`, flux monitors, `Allrun-parallel`, `n_cells` and the polygon
  section geometry. With no sample planes the PR #1 case is unchanged.
- **Parallel runs.** `foam.run(cores=N)` uses decomposePar (scotch), `mpirun -np N simpleFoam -parallel` and
  `reconstructPar -latestTime`. Docker parallel runs get `--shm-size=2g` and OpenMPI's allow-root variables, because
  Docker Desktop maps no host user. Scripts are run through `sh`, because exec bits can be lost on Windows bind mounts.
- **Guide.** `documentation/WP1-Mesh-Study-Local-Run.md`.
- **Pilot evidence.** `documentation/wp1-evidence/mesh-study-pilot/`.

## Decisions and assumptions
- Wall-resolved set: k `fixedValue 0`; omega `omegaWallFunction` with `blending stepwise` (the v2606 default, written
  explicitly); nut `nutLowReWallFunction`. Within the options plan WP1 item 1 allows.
- `kqRWallFunction` rejected for resolved walls (zero gradient; its header says it is not a wall-function condition).
- The official `turbulentFlatPlate` tutorial's `blended true` is not read by v2606 and is silently ignored; not copied.
- Growth cap 1.25 and target y+ 0.5 at mesh level 1 are generator defaults, not owner decisions; y+ <= 1 is the plan's
  gate.
- **Provisional, for review: the asymptotic range for a Richardson value.** It requires monotonic convergence, observed
  order p within 0.5-3, and GCI_32 / (r21^p GCI_21) within 1 +- 0.10. The ratio test alone is weak: with a constant
  ratio, three grids fit a power law exactly, so the ratio is about phi1/phi2 by construction.
- Study f is on the mesh hydraulic diameter and the bulk velocity from the inlet flux. The polygon section is 0.41 %
  smaller in area than the circle at L1p00.
- Owner decision (this revision): keep Python; prepare the study for local execution.

## Validation
| Check | Where | Result |
|---|---|---|
| `cd python && python -m pytest -q` (revision 2) | local, working tree | PASS, 161 passed |
| Same, clean `git archive 277d9fb` export, fresh venv, `pip install "python[test]"` | local | PASS, 161 passed |
| New verifier tests against the revision-1 verifier | local | 21 of 25 fail as intended (defect reproduced) |
| Celik et al. (2008) Table 1 example | unit test | p 1.534, phi_ext 6.1685, e_a 1.50 %, e_ext 1.71 %, GCI 2.17 %: matches |
| Hardened checker on the committed smoke case and the negative control | local | PASS (output identical to committed); FAIL |
| `python -m samfoam.mesh_study all ../runs/wp1_pilot --pilot --cores 4 --mode docker` | local Docker v2606, 4 cores | pipeline PASS, table below |
| Revision 1: `cd python && python -m pytest -q`; clean export of `b3f716b` | local | PASS, 106 passed |
| v2606 source review (tarball sha256 in the verification document) | local | done, see the verification document |
| `python -m samfoam.verify_wall_bcs all runs/wr_smoke --mode docker` | local Docker, `opencfd/openfoam-run:2606` | PASS: 52 000 cells, 238 iterations, 76.9 s on 1 core, y+ 0.374-0.952, k and nut wall max 0, y+_k max 0.0133, omega ratio 1 +- 3e-10 |
| Negative control (omega x 1.05, wall k 1e-6) | local | FAIL as intended, exit 1 |
| Tutorial-style BC set, same mesh | local Docker | f 0.0271034 vs 0.0271028 (0.002 %) |
| Hosted checks | GitHub | see the PR description |

Pilot (10 D pipe, planes 4-8 D, plug inlet; pipeline check only, **not** the study, not physics evidence):

| Mesh | Cells | y+ max | f (D_h, U_b) | iterations | solve wall time, 4 cores | gates |
|---|---|---|---|---|---|---|
| L1p00 | 52 000 | 0.952 | 0.026999 | 245 | 35 s | PASS |
| L1p31 | 114 244 | 0.780 | 0.027838 | 339 | 200 s | PASS |
| L1p71 | 255 476 | 0.640 | 0.027592 | 520 | 794 s | PASS |

Inlet and plane areas match the polygon to 4e-10, the mass imbalance is below 1e-9, and every mesh passes the wall-BC
check after reconstructPar. f converges oscillatorily (R = -0.29), so the driver correctly reports no observed order
and no extrapolation. Developing flow at 4-8 D does not give a fit with R^2 = 1 (0.998-0.9997). Parallel and serial on
the 52 000-cell mesh: 31 s and 245 iterations against 77 s and 238 iterations.

Not physics evidence: the smoke case is a 10 D developing pipe; its f is +12.5 % above smooth Colebrook, as expected
with planes at 4-8 D. The developed-flow comparison is WP1 items 2-6.

Reproduce (needs Docker and the image; the run directory `runs/` is git-ignored and machine-local):
```
cd python && pip install -e ".[test]"
python -m samfoam.verify_wall_bcs all ../runs/wr_smoke --mode docker
```

## Risks and open items
- **Cost.** Per-iteration time on this 4-core container rose faster than the cell count: 0.13, 0.59 and 1.53 s for
  52 000, 114 000 and 255 000 cells. Extrapolated to the study (0.62-3.08 M cells, a 60 D pipe, likely more
  iterations), that is several hours per fine mesh on 4 cores. This is an estimate only; a workstation with more
  cores and memory bandwidth will be faster, and the measured times will replace it.
- **Not tested on the owner's platform.** The local run has not been tried on Windows Docker Desktop or macOS. The
  `sh` invocation and the allow-root variables address the known differences.
- Open actions carried, not resolved here: the published elbow reference selection (owner, licensed copies,
  `documentation/Reference-Selection-Criteria.md`); the sudden-expansion acceptance band, fixed before WP2 results.

## Next step
1. Review revision 2, including the provisional asymptotic-range rule.
2. After merge, the owner runs on a workstation:
   `python -m samfoam.mesh_study all ../runs/wp1 --cores <N> --mode docker`, then `collect`.
3. The results and evidence then go to a new WP1 results branch and PR, where they are assessed against Colebrook and
   the GCI.
