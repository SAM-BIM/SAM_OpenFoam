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

## Validation status

| Check | Result |
| --- | --- |
| Python unit tests (36) | PASS (local, 2026-12-19) |
| Case files generated | PASS (written, inspected by eye) |
| blockMesh / checkMesh | NOT RUN (no OpenFOAM in the authoring environment) |
| simpleFoam convergence | NOT RUN |
| f_CFD vs Colebrook | NOT RUN |
| C# solution build | NOT RUN (no .NET SDK in the authoring environment) |

## Open issues and risks

- Docker image tag `opencfd/openfoam-default:2606` and the bashrc path
  `/usr/lib/openfoam/openfoam2606/etc/bashrc` are assumed, not verified.
- Dictionary syntax targets openfoam.com; cutting-plane `point`/`normal` keywords and
  `turbulenceProperties` naming must be confirmed on first run.
- Mesh independence vs wall functions: refining radially drops wall y+ below 30
  (level 1.5 → y+ ≈ 27, level 2 → ≈ 20). Decide: refine core/axial only with a
  fixed wall cell, or switch to a low-Re mesh (y+ ≈ 1). Low-Re is likely better
  for fittings with separation.
- Inlet is a uniform plug profile; the 40D development length is relied on. Fittings
  will need a mapped, fully developed inlet.
- Licensing of published K tables (e.g. ASHRAE) for redistribution: check before shipping.

## Next action

Run on a machine with Docker:

```bash
cd python && python -m samfoam.validate_pipe all ../runs/pipe_L1 --mesh-level 1
```

Then fix any dictionary errors, record f_CFD vs Colebrook here, and decide the
wall-treatment question before the elbow case.
