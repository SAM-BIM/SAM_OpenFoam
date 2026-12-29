[![Build (Windows)](https://github.com/SAM-BIM/SAM_OpenFoam/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/SAM-BIM/SAM_OpenFoam/actions/workflows/build.yml)
[![Python tests](https://github.com/SAM-BIM/SAM_OpenFoam/actions/workflows/python-tests.yml/badge.svg?branch=master)](https://github.com/SAM-BIM/SAM_OpenFoam/actions/workflows/python-tests.yml)

# SAM_OpenFoam

<a href="https://github.com/SAM-BIM/SAM">
  <img src="https://github.com/SAM-BIM/SAM/blob/master/Grasshopper/SAM.Core.Grasshopper/Resources/SAM_Small.png"
       align="left" hspace="10" vspace="6">
</a>

**SAM_OpenFoam** is part of the **SAM (Sustainable Analytical Model) Toolkit**.
It runs OpenFOAM headless to compute **local pressure-loss coefficients (K) of duct
fittings**, building a validated, traceable fitting library for ventilation design
and system balancing.

---

## Why

Friction losses are well covered by Darcy–Weisbach and Colebrook. Local losses of
fittings (bends, tees, reducers, close-coupled combinations) are where published
tables run out. This repository generates CFD cases per fitting, extracts K over a
range of Reynolds numbers and geometry ratios, and stores each value with its
inputs, mesh level and solver settings.

The network solver uses the stored coefficients, so design stays interactive and
CFD never runs inside the design loop.

## Status

Early development. Validation comes first: the pipeline must reproduce known
results before it produces new ones.

| Step | Case | Reference | State |
| --- | --- | --- | --- |
| 1 | Straight round pipe | Colebrook friction factor | Case generator done; CFD not yet run |
| 2 | 90° round elbow, r/D = 1 | Idelchik, ASHRAE duct fitting data | Planned |
| 3 | Reynolds sweep | K(Re) | Planned |
| 4 | Tee (flow split) | Published branch/main K | Planned |
| 5 | Fitting library (JSON) + C# reader | — | Planned |

## Layout

```
python/samfoam/        Case generation, solver runner, post-processing (Python; core has no dependencies,
                       library validation uses the optional jsonschema extra)
python/tests/          pytest unit tests (run without OpenFOAM)
library/               Fitting library stores (generated / approved) and example records
SAM_OpenFoam/          C# projects (SAM.Core.OpenFoam, SAM.Analytical.OpenFoam) for SAM integration
.github/workflows/     Windows build, SPDX check, Python tests, manual OpenFOAM validation
```

## Solver

- OpenFOAM **v2606** (openfoam.com), run in a pinned Docker image so results are
  reproducible on any machine.
- Default image: `opencfd/openfoam-run:2606`. Override with
  `SAMFOAM_IMAGE`; override the environment script with `SAMFOAM_BASHRC`.
- `simpleFoam`, k-ω SST, wall functions (first validation setup).

## Quick start

```bash
cd python
python -m pip install -e .[test]
python -m pytest                                   # unit tests, no OpenFOAM needed

# Straight-pipe validation (needs Docker, or OpenFOAM installed with --mode native)
python -m samfoam.validate_pipe all ../runs/pipe_L1 --mesh-level 1
```

`check` prints the CFD friction factor, the Colebrook value, the relative error,
and PASS/FAIL. It writes `samfoam_result.json` next to the case.

Generated cases go in `runs/`, which git ignores.

## Development notes

- C#: new or modified `.cs` files carry the SPDX header from `COPYRIGHT_HEADER.txt`.
- Python: same SPDX and copyright header as a `#` comment.
- Units: SI throughout. OpenFOAM pressures are kinematic (p/ρ, m²/s²).
- Loss coefficients: library K is excess K, friction counted once by the network solver
  (`documentation/K-Convention.md`). Records follow `python/samfoam/schema/fitting-record.v1.schema.json`.
- Duct network reference vectors: `python -m samfoam.duct_reference tests/data/duct_reference_networks.json
  tests/data/duct_reference_vectors.json` (from `python/`) regenerates the verification vectors for the future network
  solver; they are checked against the independent hand calculations in `documentation/Duct-Network-Hand-Calculations.md`.
  Architecture: `documentation/Phase0-SAM_UI-Ductwork-Architecture.md`.

## Licence

Free software under the **GNU Lesser General Public License v3.0 or later
(LGPL-3.0-or-later)**. See `LICENSE`, `NOTICE` and `COPYRIGHT_HEADER.txt`.
OpenFOAM is a separate program licensed under GPL-3.0; it is run as an external
process, not linked or redistributed here.
