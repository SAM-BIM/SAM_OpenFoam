# Straight-pipe first OpenFOAM run: fixes and result - PR record

First real run of the straight-pipe validation case. Base: `sow/2026-Q4` (`5f48c67a`). Branch:
`claude/cool-mayer-ivrind`. Validated content SHA: `4fc1f0552f8364d220d8cdebc125239065114f41` (code and tests).
Record-only commits follow; the final PR head and hosted checks are in the PR description.
Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched (post-merge closeout only).

## Status
Ready for review. The pipeline now runs end to end in OpenFOAM v2606 and the straight pipe agrees with Colebrook
within the 5 % tolerance at one coarse mesh level. This is a first data point, not a mesh-independent validation.

## Problem
Two assumptions from the first (OpenFOAM-less) authoring session were wrong:
1. `opencfd/openfoam-default:2606` does not exist. Docker Hub tag lists on 2026-12-19: `openfoam-default` ends at
   `2512`; `openfoam-run` has `2606`.
2. `simpleFoam` aborted at start-up: `Entry 'pointAndNormalDict' not found in dictionary
   system/controlDict/functions/plane1/sampledSurfaceDict`. In v2606 `cuttingPlane` with `planeType pointAndNormal`
   wants `point` and `normal` inside `pointAndNormalDict`.

## Change
- `python/samfoam/straight_pipe.py`: sampling planes write `pointAndNormalDict { point; normal; }`.
- `python/samfoam/foam.py`, `README.md`: default image `opencfd/openfoam-run:2606`.
- `python/tests/test_straight_pipe.py`: `test_sampling_planes_use_point_and_normal_dict`.
- `documentation/straight-pipe-evidence/mesh-0.75/`: case manifest, result, logs, sampled pressures (this record's evidence).

Not changed: physics, mesh generator, solver settings, pass criteria.

## Result (mesh level 0.75, Re = 65 963)
D = 0.2 m, L = 60 D, U = 5 m/s (nu = 1.516e-5), 126 720 hex cells, plug inlet, k-omega SST, wall functions.

| Quantity | Value |
| --- | --- |
| f from CFD (planes at 40 D and 55 D) | 0.018996 |
| f Colebrook, smooth pipe (`colebrook(re, 0.0)`; the case has a smooth wall) | 0.019656 |
| Relative error | -3.36 % (tolerance 5 %) |
| Plane pressure drift, last samples | 8.3e-8 (tolerance 1e-3) |
| Wall y+ (min / average / max) | 30.3 / 43.0 / 51.7 |
| SIMPLE convergence | converged at iteration 333 by `residualControl` (p 1e-6; U, k, omega 1e-7) |
| checkMesh | Mesh OK; max non-orthogonality 29.3, max aspect ratio 9.4 |
| Wall time | about 3.5 min, one core |

Independent hand check of the extraction from the committed sampled pressures:
dp/rho = 4.7706513 - 1.2089190 = 3.5617 m2/s2 over 15 D = 3 m, so
f = 3.5617 * 0.2 / (3 * 5^2 / 2) = 0.018995. Matches `f_cfd`.

## Decisions and assumptions
- Image: `opencfd/openfoam-run:2606` (run-time image; contains `blockMesh`, `simpleFoam`, `postProcess`,
  `checkMesh`; bashrc at `/usr/lib/openfoam/openfoam2606/etc/bashrc`, as assumed).
- The run pulled the image from `mirror.gcr.io/opencfd/openfoam-run:2606` because Docker Hub answered 429 to
  anonymous pulls from this environment. Digest used:
  `sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb` (image created 2026-06-23). It could
  not be compared with Docker Hub's digest (429). `solver_image` in the committed manifest is the mirror name.
- Pass tolerance left at 5 %.

## Files changed
- `python/samfoam/straight_pipe.py`, `python/samfoam/foam.py`, `python/tests/test_straight_pipe.py`, `README.md`
- `documentation/StraightPipe-First-Run-PR.md` (this record)
- `documentation/straight-pipe-evidence/mesh-0.75/*`

## Validation
Local (Linux container, 4 cores, Docker engine, no GPU), on `4fc1f055`:
- `cd python && python -m pytest -q`: **37 passed**.
- Mutation check: restoring the old plane syntax fails the new test (1 failed, 36 passed); restored.
- Case run, reproducible:
  `export SAMFOAM_IMAGE=mirror.gcr.io/opencfd/openfoam-run:2606` (optional; the default is the Docker Hub tag)
  `cd python && python -m samfoam.validate_pipe all ../runs/pipe_c --mesh-level 0.75 --iterations 3000 --mode docker`
  Result **PASS**; run twice (before and after the final commit) with bit-identical `f_cfd`.
- Hosted CI: see the PR description. The manual "OpenFOAM validation" workflow was **not run** by this record.

Machine-local, not committed: the full `log.simpleFoam` (3 755 lines), fields and `postProcessing/` residual and
y+ output. The committed evidence keeps the last 60 lines of the solver log.

## Unresolved, risks
- One mesh level, one Re, one diameter. No mesh-independence or Re-sweep evidence yet.
- Wall functions: minimum y+ is 30.3, at the edge of the log-layer range. Refining radially would push y+ below 30
  (est. about 27 at level 1.5, about 20 at level 2), so the mesh study needs the wall-treatment decision first.
- Inlet is a uniform plug profile; the result relies on 40 D development length. Fittings will need a mapped inlet.
- -3.4 % against Colebrook is plausible for wall-function RANS but is not explained here; a finer or low-Re study
  should show whether it shrinks.
- Docker Hub digest of `openfoam-run:2606` unverified (see above).

## Next step
Owner review of this PR. Then, as a separate decision, choose the wall treatment (fixed wall cell with core/axial
refinement, or low-Re mesh with y+ about 1; low-Re is preferred for fittings with separation) and run a mesh and
Re study on the straight pipe before starting the 90-degree elbow case.
