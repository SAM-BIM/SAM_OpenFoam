# PROJECT_PROGRESS

## Goal

Headless OpenFOAM pipeline that computes local pressure-loss coefficients (K) of
duct fittings and stores them in a traceable library. First consumer: a ventilation
design and balancing course (building services learning tool).

## Decisions

- Solver: OpenFOAM v2606 (openfoam.com line), pinned Docker image. Reason: reproducible
  runs on any machine; classic `simpleFoam` workflow matches published validation cases.
- Driver: Python, standard library only; unit tests run without OpenFOAM.
- Repository created from SAM_Template. Kept: licence files, Directory.Build.props, CI,
  SPDX check, two C# projects (SAM.Core.OpenFoam, SAM.Analytical.OpenFoam, empty for now).
  Dropped for now: Geometry and Grasshopper projects. Not copied: committed `obj/` and
  `.vs/` folders from the template (build output, should not be in git).
- Branch model as other SAM-BIM repositories: `master` is the product line without internal files;
  `AGENTS.md`, `CLAUDE.md` and this file live on `sow/2026-Q4`. Initial commit `699d9370`.
- Validation order: straight pipe → 90° elbow → Re sweep → tee → library format.

## Done (2026-12-19)

- `python/samfoam/physics.py`: Colebrook, Haaland, Darcy–Weisbach, hydraulic diameter,
  K extraction, inlet k/omega, y+ helpers.
- `python/samfoam/straight_pipe.py`: O-grid blockMesh round pipe, kOmegaSST + wall
  functions, area-averaged p on two cutting planes (40D, 55D of 60D), yPlus and
  solverInfo function objects, case manifest (`samfoam_case.json`).
- `python/samfoam/validate_pipe.py`: write / run (docker or native) / check CLI;
  PASS needs |f error| ≤ 5 % and Δp drift < 0.1 % over the last 10 % of samples.

## 2026-12-19 closeout: PR #1, straight-pipe first OpenFOAM run (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/1, base `sow/2026-Q4`, merge commit `ba7faf40`
  (merge commit, owner-approved). Tested content SHA `4fc1f055`; final head `689821ec` (record and evidence only).
- Status: merged. The straight pipe runs end to end in OpenFOAM v2606 and passes against smooth Colebrook at one
  coarse mesh. Not a mesh-independent validation.
- Work: first real run exposed two wrong assumptions, both fixed: `opencfd/openfoam-default` has no 2606 tag
  (default image now `opencfd/openfoam-run:2606`); v2606 `cuttingPlane` needs `pointAndNormalDict`. Regression
  test added (fails with the old syntax).
- Files: `python/samfoam/straight_pipe.py`, `python/samfoam/foam.py`, `python/tests/test_straight_pipe.py`,
  `README.md`, `documentation/StraightPipe-First-Run-PR.md`, `documentation/straight-pipe-evidence/mesh-0.75/`.
- Result (mesh level 0.75, Re 65 963, 126 720 cells, wall functions): f_CFD 0.018996 vs Colebrook 0.019656
  (-3.4 %, tolerance 5 %); converged by residualControl at iteration 333 (about 3.5 min, one core); wall y+
  30.3-51.7. Hand check of the extraction reproduces f_CFD. Run twice, identical.
- Validation: local `cd python && python -m pytest -q` 37 passed; local Docker run
  `python -m samfoam.validate_pipe all ../runs/pipe_c --mesh-level 0.75 --iterations 3000 --mode docker` PASS
  (image pulled from `mirror.gcr.io/opencfd/openfoam-run:2606`, digest `sha256:4229997e...7eeb`). GitHub at
  `689821ec`: Build (Windows) PASS, Python tests PASS, SPDX PASS. Independent review (GPT, supplied by the owner):
  ready to merge; reran the unit tests and reproduced f_CFD from committed data.
- Not run: manual "OpenFOAM validation" workflow; mesh and Re study.
- Decisions: plan for the next stage is draft PR #2 (wall-resolved SST proposed, not yet decided or implemented).

## Validation status

| Check | Result |
| --- | --- |
| Python unit tests (37) | PASS (local and GitHub, 2026-12-19) |
| blockMesh / checkMesh | PASS (local Docker, v2606; Mesh OK) |
| simpleFoam convergence | PASS (converged at iteration 333, residualControl) |
| f_CFD vs Colebrook | PASS at one coarse mesh (-3.4 %); mesh independence NOT RUN |
| C# solution build | PASS (GitHub Build (Windows)) |
| Manual OpenFOAM workflow on GitHub | NOT RUN |

## Open issues and risks

- Docker Hub digest of `opencfd/openfoam-run:2606` not compared (Docker Hub rate-limited this environment; a
  mirror digest was recorded). Pin by digest.
- The -3.4 % friction difference is unexplained; not attributed to the turbulence model until inlet, mesh,
  geometry (polygonal section 0.64 % small in area) and wall treatment are separated.
- Mesh independence vs wall functions: refining drops wall y+ below 30. Draft PR #2 proposes wall-resolved SST
  (y+ <= 1) for library values, with systematic refinement in all directions.
- k and omega convection schemes are first-order upwind; scheme sensitivity not yet checked.
- Inlet is a uniform plug profile; the 40D development length is relied on. Fittings
  will need a mapped, fully developed inlet.
- Licensing of published K tables (e.g. ASHRAE) for redistribution: check before shipping.

## Next action

Owner review of draft PR #2 (Phase 4 plan); implementation starts only after the plan is approved.
