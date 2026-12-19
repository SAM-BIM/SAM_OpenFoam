# WP1 three-mesh study - running it locally

Phase 4 plan WP1 items 2-7: the wall-resolved straight pipe at the MVP point (D = 0.125 m, U = 3.2595 m/s,
Re 26 876), three meshes refined in every direction, Celik et al. (2008) GCI. The driver is
`python/samfoam/mesh_study.py`. It writes, runs, checks and collects the study; this page is what a workstation needs.

## Meshes

`python -m samfoam.mesh_study plan ../runs/wp1` prints (values from the generator):

| Mesh | Cells (core, radial, axial) | Cells | h (mm) | Ratio to previous | First cell (m) | Wall growth | Est. y+ |
|---|---|---|---|---|---|---|---|
| L1p00 | 10, 30, 480 | 624 000 | 5.276 | - | 8.47e-5 | 1.151 | 0.50 |
| L1p31 | 13, 39, 629 | 1 381 913 | 4.050 | 1.303 | 6.47e-5 | 1.114 | 0.38 |
| L1p71 | 17, 51, 821 | 3 084 497 | 3.100 | 1.306 | 4.96e-5 | 1.086 | 0.29 |

h = (V/N)^(1/3). Levels 1, 1.31, 1.71 are used, not 1, 1.3, 1.69: cell counts are rounded, and 1.3 would give an
achieved coarse ratio of 1.299. `write` refuses levels whose achieved ratio is below 1.3. The first-cell height is
divided by the level, so the wall layer is refined with the rest of the mesh. Pipe 60 D long; pressure planes at 30, 35,
40, 45, 50 and 55 D for a least-squares line; inlet and outlet flux monitors.

## Prerequisites

- Python 3.10 or later.
- Either Docker (Docker Desktop on Windows or macOS) with the image `opencfd/openfoam-run:2606`, or a native
  OpenFOAM v2606 (`--mode native`; set `SAMFOAM_BASHRC` if its `etc/bashrc` is not at
  `/usr/lib/openfoam/openfoam2606/etc/bashrc`).
- Docker Desktop: give the VM the cores you pass to `--cores`, and memory. The planning figure is about 1 GB per
  million cells, so about 3-4 GB for the finest mesh plus the reconstruct step; this is an estimate to be replaced by the
  measured value.
- Disk: about 3 GB free for the three meshes (ASCII fields, decomposed and reconstructed copies of the last time only).
- If the image tag cannot be pulled under that name, pull it from a mirror and set `SAMFOAM_IMAGE`, for example
  `SAMFOAM_IMAGE=mirror.gcr.io/opencfd/openfoam-run:2606`. The digest used for the committed runs is
  `sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb`.

## Commands

From a checkout of this branch:

```
cd python
python -m pip install -e ".[test]"
python -m pytest -q                                           # no OpenFOAM needed
python -m samfoam.mesh_study plan  ../runs/wp1
python -m samfoam.mesh_study all   ../runs/wp1 --cores 8 --mode docker
python -m samfoam.mesh_study collect ../runs/wp1             # writes documentation/wp1-evidence/mesh-study/
```

Use the number of physical cores for `--cores`. Install with `-e`: `collect` writes into this checkout's
`documentation/` folder (or pass `--dest`).

- `run` takes the meshes in order, coarse first. A mesh that completed is skipped, so an interrupted study is resumed
  by running the same command again; `--force` re-runs a mesh.
- In parallel, each mesh runs `blockMesh`, `checkMesh`, `decomposePar` (scotch), `mpirun -np N simpleFoam -parallel`
  and `reconstructPar -latestTime`, then `checkMesh -writeFields '(wallDistance)'` for the wall check.
- Docker runs mount the case folder and use `--shm-size=2g` (MPI shared memory; Docker's default is 64 MB). They allow
  OpenMPI to run as root inside the throwaway container, which Docker Desktop needs because it maps no host user.
- `check` (also the last step of `all`) does not run OpenFOAM. It writes `runs/wp1/study_result.json` and
  `runs/wp1/study_summary.md` and exits 1 if a per-mesh gate fails.

## What `check` reports

Per mesh:
- cells, h, wall layer (first cell, growth);
- section area of the inlet patch and of every plane, against the inscribed polygon and the circle (the mesh section is
  a 4 n_core-sided polygon, 0.41 % smaller than the circle at L1p00);
- wetted perimeter and hydraulic diameter of the polygon;
- bulk velocity from the inlet flux, and mass imbalance (Q_out - Q_in) / Q_in;
- the p(z) least-squares line (slope, R^2, largest residual) and its gradient;
- f = (dp/dz) D_h / (U_b^2 / 2) on the hydraulic diameter and the bulk velocity. The basis is stated in the result, and
  f on the nominal D and U is reported as well. Re_b and smooth Colebrook at Re_b are given for context;
- gradient drift over the last 100 iterations, solver iterations, continuity errors, ExecutionTime and ClockTime from
  the log, and wall time measured by the driver;
- wall y+ (yPlus function object) and the low-Re wall-BC check (`samfoam.verify_wall_bcs`).

Gates per mesh: wall y+ max <= 1, solver converged (residualControl met), wall-BC check PASS.

Across meshes: Celik et al. (2008) for f and dp/dz (U_b is set by the plug inlet, so its mesh-to-mesh differences are round-off). This gives r21, r32, the convergence type, the observed order
p, e_a21, GCI_fine21 (Fs = 1.25) and GCI_32. The Richardson value is reported only "in the asymptotic range". That is
defined here, provisionally and for review, as monotonic convergence with p within 0.5-3 and GCI_32 / (r21^p GCI_21)
within 1 +- 0.10. The second test alone is weak: with a constant ratio, three grids fit a power law exactly, so the
ratio is about phi1/phi2 by construction. The study also compares the fine mesh's iterative drift with the fine-to-medium
change.

## What to send back

Commit `documentation/wp1-evidence/mesh-study/` (from `collect`: `study_result.json`, `study_summary.md`, and per mesh
the manifest, timing, wall check, mesh and decomposition logs and a solver-log tail; no fields), or attach the same
files to the PR. Note the machine: CPU model, cores used, memory, OS, Docker or native.

## Pilot

`--pilot` runs the same pipeline on a 10 D pipe with planes at 4-8 D (52 000, 114 244 and 255 476 cells). It exercises
every step, parallel included, in minutes. Its friction factors are those of developing flow from a plug inlet. It is
**not** the study and its GCI is not evidence. The pilot's coarse ratio is 1.299 because its axial counts round
differently; `write` warns and continues for the pilot only.
