# WP1 increment 1 - v2606 low-Re wall boundary conditions and local mesh-study driver - PR record

Phase 4 plan WP1 item 1 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, merged `bf704a68`). Base:
`sow/2026-Q4` (`086d9fa`). Branch: `claude/wp1-lowre-wall-bcs`. PR: #4. Validated content SHA (revision 5, after
review 4): `116f4ce14e35c5f13158010be7b2c275affdc246`; revision 4 was `5e56552`, revision 3 `fa93938`, revision 2 `277d9fb`, revision 1 `b3f716bb`. Record-only commits follow; the final
PR head and hosted checks are in the PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status
Revision 5 ready for review. WP1 item 1 is done: the wall-resolved BC set is confirmed against the v2606 sources and
checked on a real v2606 run. Reviews 1-4 are addressed (sections "Revision 2" to "Revision 5"). The three-mesh study (WP1 items 2-7) is
**prepared for local execution, not run**. Its driver, tests, guide and a pipeline pilot are in this PR. Running the
study is the owner's, on a workstation (owner decision: keep Python, run locally). **The production study is on hold**
until the owner releases it.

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

## Revision 3 (review 2)
- **No pilot/production case reuse.** `write` records the study kind and levels in `samfoam_study.json`.
  - A folder of the other kind, or with other levels, is refused, even with `--force`.
  - A mismatched mesh folder is refused. With `--force` it is deleted (only if it holds a samfoam case) and rewritten.
  - `run` and `check` refuse a folder with no record or of the other kind, and any mesh whose parameters are not this
    study's.
  - Run records carry the hash of the case parameters: a mesh is skipped, or evaluated, only when the hash matches.
- **No extrapolation when mesh validation fails.** Validation covers, per mesh, checkMesh OK, section area against the
  polygon, y+ max <= 1.5, converged, wall BCs, imbalance <= 0.1 % and drift <= 0.1 %. Across meshes it covers achieved
  ratios >= 1.3 and the largest drift < 10 % of the smallest mesh-to-mesh change of f. If any of these fails, f_ext
  and e_ext are withheld for every quantity.
- **WP1 acceptance gates enforced** (`GATES`; plan section 6 plus the review-2 rules):
  - production study only;
  - mesh validation;
  - fine f against Colebrook <= 3 %;
  - fine GCI on f <= 2 %, which needs monotonic convergence and p in 0.5-3;
  - y+ max <= 1.5 on every mesh; meshes above the target of 1 are listed as exceptions to document;
  - imbalance <= 0.1 %;
  - drift <= 0.1 %;
  - drift/mesh change <= 10 %;
  - ratio >= 1.3.

  `check` exits 0 for production only if all pass, and for the pilot only if every per-mesh gate passes. A pilot is
  never accepted. The plan's straight-pipe "K_gross = 0 within fit uncertainty" is left to WP2.
- **Owner-accepted rules recorded in the plan.** Section 6 now lists p in 0.5-3 and drift below 10 % of the
  mesh-to-mesh change.
- **Tests.** 29 new cases in `python/tests/test_mesh_study.py`. Seven mutations each fail at least one test:
  extrapolation not gated, kind check removed, write accepting another study's folder, per-case match removed,
  Colebrook gate off, iterative gate off, run hash ignored.

## Revision 4 (review 3)
- **Complete, time-aligned pressure history required for drift.** Revision 3 paired the end planes' samples by
  position, not by iteration, and accepted fewer than 10 samples (`min(10, n)`). Now `aligned_history` requires:
  - at least 10 samples on every pressure plane;
  - the same last 10 iterations on every plane (no offset, gap or early stop);
  - finite values in that window;
  - both flux monitors ending at the same final iteration.

  A restart's repeated iteration keeps its last value.
- **Drift definition.** The drift is the spread of the least-squares gradient (all planes) over the 10 aligned samples.
  p and Q are taken at the last aligned sample.
- **Incomplete history.** It fails the new per-mesh gate `pressure_history_complete` and the drift gate. Drift is
  reported as null (never Infinity in JSON) and treated as unbounded, so mesh validation fails, every Richardson value
  is withheld and acceptance fails. The study report is still written.
- **Tests.** 13 new cases: fewer than 10 samples (1, 5, 9), exactly 10, one shorter plane, a time-shifted plane, a
  missing sample, early stop, nan in the window, a misaligned flux monitor, restart duplicates, and the report with an
  incomplete history.
  - All 13 fail against the revision-3 code; all pass with the fix.
  - Four mutations (no minimum count, no alignment check, flux time unchecked, incomplete history not gated) each
    fail at least one test.
- **Pilot evidence.** Re-checked with `check` only; no OpenFOAM re-run, since the history rule changes no simulation.
  All three meshes have complete histories (iterations 150-240, 240-330 and 450-540). Drift is unchanged to two
  figures: 5.0e-4, 5.1e-4 and 5.1e-5.

## Revision 5 (review 4)
GPT reproduced two holes in revision 4. Both passed because every monitor was cut the same way, so the samples stayed
aligned with each other:
1. Removing iteration 260 from every plane restored PASS after a 1 % disturbance there had failed acceptance.
2. Truncating every pressure and flux monitor at 150, while the solver ran to 300, passed.

Fix:
- `aligned_history` also requires the last 10 samples to be consecutive at the write interval. The interval is
  `MONITOR_WRITE_INTERVAL` = 10, now one constant shared with the generated function objects.
- `evaluate_case` requires the last aligned sample to equal the latest scheduled write at or before the solver's
  final iteration: floor(final / 10) x 10. The final iteration is the converged iteration, or the last iteration run
  when endTime is reached. A log without a final iteration is rejected.
- The pilot's legitimate case is kept: converged at 245 with the last write at 240.
- A failure is an incomplete history, with the effects of revision 4: drift not assessed, mesh validation failed, no
  Richardson value, acceptance failed.

Tests: 8 new cases:
- both reproductions, with suppression checked;
- convergence at 245 accepted with writes to 240;
- convergence at 250 with writes to 240 rejected;
- a run to endTime;
- a log without iterations;
- a gap shared by every series;
- the interval written to the case.

Against the revision-4 code, the reproductions fail; all pass with the fix. Three mutations each fail at least one
test: no gap check, no final-write check, and an exact solver-end match that would reject the 245/240 case.

Pilot re-checked with `check` (no OpenFOAM run): every history is complete and ends at its expected write (solver
245/339/541, last sample 240/330/540). Mesh validation still fails only on the pilot's coarse ratio of 1.299.

## Decisions and assumptions
- Wall-resolved set: k `fixedValue 0`; omega `omegaWallFunction` with `blending stepwise` (the v2606 default, written
  explicitly); nut `nutLowReWallFunction`. Within the options plan WP1 item 1 allows.
- `kqRWallFunction` rejected for resolved walls (zero gradient; its header says it is not a wall-function condition).
- The official `turbulentFlatPlate` tutorial's `blended true` is not read by v2606 and is silently ignored; not copied.
- Growth cap 1.25 and target y+ 0.5 at mesh level 1 are generator defaults, not owner decisions; y+ <= 1 is the plan's
  gate.
- **The asymptotic range for a Richardson value** requires monotonic convergence, an observed order p within 0.5-3
  (owner-accepted in review 2), mesh validation passing, and GCI_32 / (r21^p GCI_21) within 1 +- 0.10. The ratio test alone is weak: with a constant
  ratio, three grids fit a power law exactly, so the ratio is about phi1/phi2 by construction.
- Study f is on the mesh hydraulic diameter and the bulk velocity from the inlet flux. The polygon section is 0.41 %
  smaller in area than the circle at L1p00.
- Owner decision (this revision): keep Python; prepare the study for local execution.

## Validation
| Check | Where | Result |
|---|---|---|
| `cd python && python -m pytest -q` (revision 5) | local, working tree | PASS, 211 passed |
| Same, clean `git archive 116f4ce` export, fresh venv, `pip install "python[test]"` | local | PASS, 211 passed |
| Review-4 reproductions against the revision-4 code; three mutations of the fix | local | reproductions fail on revision 4; each mutation fails at least one test |
| Pilot `check --pilot` with revision 5 (existing v2606 output) | local | exit 0; histories complete, final samples 240/330/540 for solver ends 245/339/541 |
| Revision 4: pytest; clean export of `5e56552` | local | PASS, 203 passed |
| New history tests against the revision-3 code; four mutations of the fix | local | 13 of 13 fail; each mutation fails at least one test |
| Pilot `check --pilot` with revision 4 (existing v2606 output) | local | exit 0; histories complete; acceptance FAIL as designed |
| Revision 3: pytest; clean export of `fa93938` | local | PASS, 190 passed |
| Seven mutations of the revision-3 guards and gates | local | each fails at least one test |
| Pilot re-run with revision 3 (`all ../runs/wp1_pilot --pilot --cores 4`) | local Docker v2606 | pipeline PASS (exit 0, every per-mesh gate passes); acceptance FAIL as designed: pilot kind, coarse ratio 1.299, f +14.5 % vs Colebrook (developing flow), oscillatory so no GCI; no Richardson value reported. Production `check`/`run` on the pilot folder refused, exit 2 |
| Revision 2: pytest; clean export of `277d9fb` | local | PASS, 161 passed |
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
| L1p00 | 52 000 | 0.952 | 0.026999 | 245 | 41 s | PASS |
| L1p31 | 114 244 | 0.780 | 0.027838 | 339 | 220 s | PASS |
| L1p71 | 255 476 | 0.640 | 0.027593 | 541 | 1 001 s | PASS |

These are the revision-3 re-run figures (committed evidence). Revision 2's run gave the same f to 1e-6 with
35/200/794 s and 520 iterations on the finest mesh; wall time on this shared container varies.

The revision-3 gates on this run: every per-mesh gate passes, and drift/mesh change is 0.058. Mesh validation fails
only on the pilot's coarse ratio of 1.299, so no Richardson value is reported, and WP1 acceptance fails. Inlet and plane areas match the polygon to 4e-10, the mass imbalance is below 1e-9, and every mesh passes the wall-BC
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
1. Review revision 5.
2. After merge, and only once the owner releases the production study, run on a workstation:
   `python -m samfoam.mesh_study all ../runs/wp1 --cores <N> --mode docker`, then `collect`.
3. The results and evidence then go to a new WP1 results branch and PR, where they are assessed against Colebrook and
   the GCI.
