# WP1 item 1 - OpenFOAM v2606 low-Re wall boundary conditions: verification

Phase 4 plan WP1 item 1 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`): confirm the wall-resolved
wall boundary conditions against the v2606 sources before any mesh study. This document records what the sources say,
the boundary conditions chosen, and a runtime check on a real v2606 run. It is verification of the boundary-condition
behaviour only. It is **not** evidence of physical correctness: the smoke case is a 10 D developing pipe.

## Chosen boundary conditions (`wall_treatment = "wall_resolved"`)

| Field | Wall BC | Behaviour in v2606 at y+ <= 1 |
|---|---|---|
| U | `noSlip` | U = 0 |
| k | `fixedValue; value uniform 0` | k = 0 at the wall face |
| omega | `omegaWallFunction; blending stepwise` | omega fixed in the wall-adjacent cell to omega_vis = 6 nu / (beta1 y^2) |
| nut | `nutLowReWallFunction` | nut = 0 at the wall face |
| p | `zeroGradient` | unchanged |

Wall-function mode (`wall_treatment = "wall_functions"`, the default) keeps the PR #1 set: `kqRWallFunction`,
`omegaWallFunction`, `nutkWallFunction`, with the target y+ >= 30. The generator (`straight_pipe.WALL_BCS`) holds both
sets; `PipeCase.validate()` rejects wall-resolved cases with target y+ > 1 or wall-normal growth > 1.25, and
wall-function cases with target y+ < 30.

Why this set, not the alternatives:
- k `fixedValue 0` rather than `kqRWallFunction`: `kqRWallFunction` is a zero-gradient wrapper. Its own header says it
  "is not a wall-function condition". Zero gradient at a no-slip wall is wrong for a resolved sublayer, where k ~ y^2.
  `kLowReWallFunction` (fixedValue with a stepwise viscous/log value) was not chosen: at a resolved wall the exact
  value is 0 and a plain `fixedValue 0` has no model constants.
- nut `nutLowReWallFunction` rather than `fixedValue 0`: both give nut = 0; `nutLowReWallFunction` also makes the
  `yPlus` function object report y+ from the wall shear without a wall-function law.
- omega `omegaWallFunction` with `blending stepwise` written explicitly: stepwise is already the default; writing it
  makes the case file self-describing and protects against a changed default.

## Source review (v2606)

Source: `OpenFOAM-v2606.tgz` from the OpenFOAM SourceForge release area, sha256
`2a1310e3ed192cc4c521e1d22dcc176f57bec61160c878dc4348f21d6672294d` (build dated 25 Jun 2026). The runtime image is
`opencfd/openfoam-run:2606` (pulled via `mirror.gcr.io`, digest
`sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb`). Paths are relative to
`src/TurbulenceModels/turbulenceModels/derivedFvPatchFields/wallFunctions/`.

- `omegaWallFunctions/omegaWallFunction/omegaWallFunctionFvPatchScalarField.C`
  - line 208: y+ = Cmu^0.25 y sqrt(k_P) / nu_w (y+ from k, not from wall shear);
  - line 217: omega_vis = 6.0 nu_w / (beta1 y^2);
  - line 227: omega_log = sqrt(k_P) / (Cmu^0.25 kappa y);
  - lines 231-245: `STEPWISE` uses omega_log when y+ > yPlusLam, else omega_vis;
  - line 328: G (production) is overwritten only off the stepwise viscous branch, so the resolved-sublayer
    production is left to the model;
  - lines 364 and 403: beta1 defaults to 0.075.
- `wallFunction/wallFunctionBlenders/wallFunctionBlenders.C`
  - lines 39-41 and 53: blender names, default `STEPWISE`;
  - lines 67-69: the keyword read is `blending` (`stepwise`, `max`, `binomial`, `exponential`, `tanh`).
- `nutWallFunctions/nutLowReWallFunction/nutLowReWallFunctionFvPatchScalarField.C`, `calcNut()` (line 39): returns a
  zero field.
- `kqRWallFunctions/kqRWallFunction/kqRWallFunctionFvPatchField.H`, line 38: "It is not a wall-function condition";
  it derives from `zeroGradientFvPatchField`.
- yPlusLam with the defaults kappa = 0.41, E = 9.8 is 11.5301 (`verify_wall_bcs.y_plus_lam()`, unit-tested).

Observation on the official tutorial:
`tutorials/incompressible/simpleFoam/turbulentFlatPlate/setups.orig/kOmegaSST/0.orig/` uses `kqRWallFunction`,
`omegaWallFunction` with `blended true`, and `nutUSpaldingWallFunction`. v2606 does not read `blended`; the solver
log shows no warning for it, so it is ignored silently and stepwise applies. We do not copy that keyword.

## Runtime check (v2606, Docker)

Smoke case: `verify_wall_bcs.smoke_case()` = MVP preset (D = 0.125 m, U = 3.2595 m/s, Re 26 876, target y+ 0.5,
30 radial cells, growth 1.1509) with L = 10 D, 4 cells per D axially, planes at 4 D and 8 D. 52 000 cells,
`checkMesh` OK (max aspect ratio 372, max skewness 1.008).

```
python -m samfoam.verify_wall_bcs all runs/wr_smoke --mode docker
```

| Check | Result |
|---|---|
| v2606 accepts the BC set | yes, no FATAL; only the standard `allowSystemOperations` warning |
| Convergence | 238 iterations, 76.9 s on 1 core |
| Wall y+ (yPlus function object) | min 0.374, max 0.952, mean 0.462 |
| k on 1 600 wall faces | max abs 0 |
| nut on 1 600 wall faces | max abs 0 |
| y+_k in wall-adjacent cells (viscous branch needs < 11.53) | max 0.0133 |
| omega_P / omega_vis, y from `checkMesh -writeFields '(wallDistance)'` | 0.9999999997 to 1.0000000002 (tolerance 2 %) |
| Overall | **PASS** |

Data checks (added after review 1 of PR #4). `check` refuses, with `FieldDataError` (CLI: FAIL, exit 1, the
reason in `samfoam_wall_bc_check.json`):
- any nan or inf in k, omega, nut or wallDistance, internal or on the wall;
- a cell list whose length differs from the mesh cell count (from the `nCells` note in `constant/polyMesh/owner`, or
  max(owner) + 1 without it);
- a wall list whose length differs from the patch face count;
- a missing wall entry or value;
- a non-positive wall distance in a wall cell, and a non-finite or non-positive nu.

The reader also refuses binary fields, unterminated lists and lists whose count differs from the values present. Lists
are never truncated or padded.

The independent wall distance agrees with the solver's to round-off here, so the 2 % tolerance (kept for curved walls
where mesh-wave and face-normal distances differ) is not used.

Negative control (scratch copy of the converged case, wall-cell omega x 1.05 and wall k = 1e-6, then `check`):
`k_wall_zero` false, `omega_matches_viscous_value` false (ratio 1.05), exit code 1. The checker detects both faults.

Tutorial-style set on the same mesh (`kqRWallFunction`, `omegaWallFunction` without `blending`,
`nutUSpaldingWallFunction`): converged in 238 iterations, same y+ range. f = 0.0271034 vs 0.0271028 for the chosen
set (0.002 %). At y+ < 1 both sets give the same answer; the choice above is for correctness of intent, not a change
of result on this case. Both are +12.5 % above smooth Colebrook (0.02410): expected for a 10 D plug-inlet developing
pipe with planes at 4-8 D; the developed-flow comparison is WP1 items 2-6.

Evidence (committed, small files only; fields are not committed):
`documentation/wp1-evidence/wall-bc-smoke/`
- `plan-bcs/`: case manifest, result, wall-BC check, `log.blockMesh`, `log.checkMesh`, solver log tail, the three wall
  `boundaryField` blocks as written;
- `tutorial-bcs/`: manifest, result, solver log tail, `boundaryField` blocks;
- `negative-control/samfoam_wall_bc_check.json`.

## Limits

- One coarse case at one Re; the BC behaviour (exact zeros, viscous branch, omega_vis) does not depend on mesh size,
  but y+ <= 1 must be re-checked on every production mesh (the generator targets 0.5 at mesh level 1 and divides
  the first-cell height by the mesh level, so a level-1.3 mesh has a first cell 1/1.3 as high).
- Steady RANS k-omega SST, smooth wall. Roughness, transition and other low-Re models are out of scope.
- The source review covers v2606 only; a different OpenFOAM version needs this check repeated.
