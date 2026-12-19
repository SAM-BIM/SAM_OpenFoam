# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Straight round pipe: the first validation case of the pipeline.

Generates a complete OpenFOAM (openfoam.com, v2606) case:

* blockMesh O-grid (centre square + four outer blocks), axis along +z,
  radial grading set from a target wall y+ for wall functions;
* simpleFoam, k-omega SST, wall functions;
* area-averaged pressure on two cutting planes inside the developed region.

The friction factor obtained from the pressure gradient between the planes
is compared with Colebrook. Agreement here is the precondition for trusting
the same setup on fittings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from . import foam
from .physics import (AIR_20C, Fluid, colebrook, friction_velocity, inlet_turbulence,
                      reynolds, wall_distance_for_yplus)


@dataclass
class PipeCase:
    """Parameters of the straight-pipe case. Lengths in m, velocity in m/s."""

    diameter: float = 0.2
    velocity: float = 5.0
    length_d: float = 60.0  # pipe length in diameters
    plane1_d: float = 40.0  # first sampling plane, in diameters from inlet
    plane2_d: float = 55.0  # second sampling plane
    fluid: Fluid = field(default_factory=lambda: AIR_20C)
    target_yplus: float = 50.0  # wall-function range ~30-100
    mesh_level: float = 1.0  # multiplies all cell counts (refinement studies)
    inner_square_ratio: float = 0.4  # half-width of the O-grid core square / R
    n_core: int = 10  # cells across the core square (level 1)
    n_radial: int = 12  # cells from core to wall (level 1)
    cells_per_d_axial: float = 8.0  # axial cells per diameter (level 1)
    end_iterations: int = 3000

    # ----- derived quantities -------------------------------------------------
    @property
    def radius(self) -> float:
        return 0.5 * self.diameter

    @property
    def length(self) -> float:
        return self.length_d * self.diameter

    @property
    def re(self) -> float:
        return reynolds(self.velocity, self.diameter, self.fluid.nu)

    @property
    def f_reference(self) -> float:
        """Smooth-pipe Colebrook friction factor at the case Reynolds number."""
        return colebrook(self.re, 0.0)

    def counts(self) -> tuple[int, int, int]:
        nc = max(2, round(self.n_core * self.mesh_level))
        nr = max(2, round(self.n_radial * self.mesh_level))
        nz = max(2, round(self.cells_per_d_axial * self.length_d * self.mesh_level))
        return nc, nr, nz

    def first_cell_height(self) -> float:
        """Wall-adjacent cell height giving target y+ at the cell centre."""
        u_tau = friction_velocity(self.velocity, self.f_reference)
        return 2.0 * wall_distance_for_yplus(self.target_yplus, u_tau, self.fluid.nu)

    def estimated_wall_yplus(self) -> float:
        """y+ at the wall-adjacent cell centre for the mesh actually generated
        (from the Colebrook friction velocity; the CFD yPlus field is the check)."""
        _, nr, _ = self.counts()
        span = self.radius * (1.0 - self.inner_square_ratio)
        g = geometric_expansion(span, nr, self.first_cell_height())
        r = g ** (1.0 / (nr - 1)) if g != 1.0 else 1.0
        first = span / nr if r == 1.0 else span * (r - 1.0) / (r ** nr - 1.0)
        u_tau = friction_velocity(self.velocity, self.f_reference)
        return 0.5 * first * u_tau / self.fluid.nu

    def validate(self) -> None:
        if not 0 < self.plane1_d < self.plane2_d < self.length_d:
            raise ValueError("need 0 < plane1_d < plane2_d < length_d")
        if not 0.2 <= self.inner_square_ratio <= 0.6:
            raise ValueError("inner_square_ratio should be within 0.2-0.6")
        if self.re < 4000:
            raise ValueError(f"Re={self.re:.0f} is not turbulent; this case targets turbulent flow")


def geometric_expansion(total: float, n: int, first: float) -> float:
    """blockMesh expansion ratio (last/first cell) so n cells of growing size,
    starting at ``first``, fill ``total``. Returns 1.0 when uniform cells are
    already no larger than ``first``."""
    if n < 1 or total <= 0 or first <= 0:
        raise ValueError("invalid grading input")
    if first * n >= total:
        return 1.0
    # Solve first * (r^n - 1)/(r - 1) = total for r > 1 by bisection.
    lo, hi = 1.0 + 1e-12, 2.0
    def span(r: float) -> float:
        return first * (r ** n - 1.0) / (r - 1.0)
    while span(hi) < total:
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if span(mid) < total:
            lo = mid
        else:
            hi = mid
    r = 0.5 * (lo + hi)
    return r ** (n - 1)


def block_mesh_dict(case: PipeCase) -> str:
    """O-grid blockMeshDict for a straight round pipe along +z."""
    r_ = case.radius
    a = case.inner_square_ratio * r_
    c = r_ / math.sqrt(2.0)
    z0, z1 = 0.0, case.length
    nc, nr, nz = case.counts()
    # Cells grow from the wall towards the core: expansion = last/first > 1
    # along the inward radial direction of each outer block.
    grading = geometric_expansion(r_ - a, nr, case.first_cell_height())

    pts2d = [(-a, -a), (a, -a), (a, a), (-a, a), (-c, -c), (c, -c), (c, c), (-c, c)]
    vertices = [(x, y, z0) for x, y in pts2d] + [(x, y, z1) for x, y in pts2d]

    def hexb(v: tuple[int, int, int, int], n1: int, n2: int, g2: float) -> str:
        ids = list(v) + [i + 8 for i in v]
        return (f"    hex ({' '.join(map(str, ids))}) ({n1} {n2} {nz}) "
                f"simpleGrading (1 {g2:.6g} 1)")

    blocks = [
        hexb((0, 1, 2, 3), nc, nc, 1.0),
        hexb((4, 5, 1, 0), nc, nr, grading),
        hexb((5, 6, 2, 1), nc, nr, grading),
        hexb((6, 7, 3, 2), nc, nr, grading),
        hexb((7, 4, 0, 3), nc, nr, grading),
    ]
    arc_mid = {(4, 5): (0, -r_), (5, 6): (r_, 0), (6, 7): (0, r_), (7, 4): (-r_, 0)}
    edges = []
    for (i, j), (x, y) in arc_mid.items():
        edges.append(f"    arc {i} {j} ({x:.9g} {y:.9g} {z0:.9g})")
        edges.append(f"    arc {i + 8} {j + 8} ({x:.9g} {y:.9g} {z1:.9g})")

    inlet = ["(0 3 2 1)", "(4 0 1 5)", "(5 1 2 6)", "(6 2 3 7)", "(7 3 0 4)"]
    outlet = ["(8 9 10 11)", "(12 13 9 8)", "(13 14 10 9)", "(14 15 11 10)", "(15 12 8 11)"]
    wall = ["(4 5 13 12)", "(5 6 14 13)", "(6 7 15 14)", "(7 4 12 15)"]

    def patch(name: str, ptype: str, faces: list[str]) -> str:
        body = "\n".join(f"            {f}" for f in faces)
        return f"    {name}\n    {{\n        type {ptype};\n        faces\n        (\n{body}\n        );\n    }}"

    vtx = "\n".join(f"    ({x:.9g} {y:.9g} {z:.9g})" for x, y, z in vertices)
    return foam.header("dictionary", "blockMeshDict") + f"""
scale 1;

vertices
(
{vtx}
);

blocks
(
{chr(10).join(blocks)}
);

edges
(
{chr(10).join(edges)}
);

boundary
(
{patch('inlet', 'patch', inlet)}
{patch('outlet', 'patch', outlet)}
{patch('wall', 'wall', wall)}
);
"""


def _plane_function(name: str, z: float) -> str:
    return f"""    {name}
    {{
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        writeControl    timeStep;
        writeInterval   10;
        log             false;
        writeFields     false;
        regionType      sampledSurface;
        name            {name};
        sampledSurfaceDict
        {{
            type        cuttingPlane;
            planeType   pointAndNormal;
            pointAndNormalDict
            {{
                point   (0 0 {z:.9g});
                normal  (0 0 1);
            }}
            interpolate false;
        }}
        operation       areaAverage;
        fields          (p);
    }}"""


def control_dict(case: PipeCase) -> str:
    z1 = case.plane1_d * case.diameter
    z2 = case.plane2_d * case.diameter
    return foam.header("dictionary", "controlDict") + f"""
application     simpleFoam;
startFrom       latestTime;
startTime       0;
stopAt          endTime;
endTime         {case.end_iterations};
deltaT          1;
writeControl    timeStep;
writeInterval   {case.end_iterations};
purgeWrite      1;
writeFormat     ascii;
writePrecision  10;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;

functions
{{
{_plane_function('plane1', z1)}
{_plane_function('plane2', z2)}
    yPlus
    {{
        type            yPlus;
        libs            (fieldFunctionObjects);
        writeControl    writeTime;
    }}
    residuals
    {{
        type            solverInfo;
        libs            (utilityFunctionObjects);
        fields          (U p k omega);
    }}
}}
"""


FV_SCHEMES = foam.header("dictionary", "fvSchemes") + """
ddtSchemes      { default steadyState; }
gradSchemes
{
    default         Gauss linear;
    grad(U)         cellLimited Gauss linear 1;
}
divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwind grad(U);
    div(phi,k)      bounded Gauss upwind;
    div(phi,omega)  bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes   { default corrected; }
wallDist        { method meshWave; }
"""

FV_SOLUTION = foam.header("dictionary", "fvSolution") + """
solvers
{
    p
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-8;
        relTol          0.05;
    }
    "(U|k|omega)"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-8;
        relTol          0.1;
    }
}
SIMPLE
{
    nNonOrthogonalCorrectors 0;
    consistent      yes;
    residualControl
    {
        p               1e-6;
        U               1e-7;
        "(k|omega)"     1e-7;
    }
}
relaxationFactors
{
    equations
    {
        U               0.9;
        "(k|omega)"     0.7;
    }
}
"""

TURBULENCE_PROPERTIES = foam.header("dictionary", "turbulenceProperties") + """
simulationType  RAS;
RAS
{
    RASModel        kOmegaSST;
    turbulence      on;
    printCoeffs     on;
}
"""


def _fields(case: PipeCase) -> dict[str, str]:
    k_in, omega_in = inlet_turbulence(case.velocity, case.diameter)
    u = case.velocity
    return {
        "U": foam.field("volVectorField", "U", "[0 1 -1 0 0 0 0]", "(0 0 0)", {
            "inlet": f"type fixedValue; value uniform (0 0 {u:.9g});",
            "outlet": "type inletOutlet; inletValue uniform (0 0 0); value uniform (0 0 0);",
            "wall": "type noSlip;",
        }),
        "p": foam.field("volScalarField", "p", "[0 2 -2 0 0 0 0]", "0", {
            "inlet": "type zeroGradient;",
            "outlet": "type fixedValue; value uniform 0;",
            "wall": "type zeroGradient;",
        }),
        "k": foam.field("volScalarField", "k", "[0 2 -2 0 0 0 0]", f"{k_in:.9g}", {
            "inlet": f"type fixedValue; value uniform {k_in:.9g};",
            "outlet": f"type inletOutlet; inletValue uniform {k_in:.9g}; value uniform {k_in:.9g};",
            "wall": f"type kqRWallFunction; value uniform {k_in:.9g};",
        }),
        "omega": foam.field("volScalarField", "omega", "[0 0 -1 0 0 0 0]", f"{omega_in:.9g}", {
            "inlet": f"type fixedValue; value uniform {omega_in:.9g};",
            "outlet": f"type inletOutlet; inletValue uniform {omega_in:.9g}; value uniform {omega_in:.9g};",
            "wall": f"type omegaWallFunction; value uniform {omega_in:.9g};",
        }),
        "nut": foam.field("volScalarField", "nut", "[0 2 -1 0 0 0 0]", "0", {
            "inlet": "type calculated; value uniform 0;",
            "outlet": "type calculated; value uniform 0;",
            "wall": "type nutkWallFunction; value uniform 0;",
        }),
    }


def write_case(case: PipeCase, directory: Path) -> Path:
    """Write the full OpenFOAM case to ``directory`` and return it."""
    case.validate()
    d = Path(directory)
    files = {
        "system/blockMeshDict": block_mesh_dict(case),
        "system/controlDict": control_dict(case),
        "system/fvSchemes": FV_SCHEMES,
        "system/fvSolution": FV_SOLUTION,
        "constant/transportProperties": foam.header("dictionary", "transportProperties")
        + f"\ntransportModel  Newtonian;\nnu              {case.fluid.nu:.9g};\n",
        "constant/turbulenceProperties": TURBULENCE_PROPERTIES,
        "Allrun": "#!/bin/sh\nset -e\ncd \"${0%/*}\"\nblockMesh > log.blockMesh 2>&1\n"
                  "checkMesh > log.checkMesh 2>&1\nsimpleFoam > log.simpleFoam 2>&1\n",
    }
    files.update({f"0/{name}": text for name, text in _fields(case).items()})
    for rel, text in files.items():
        path = d / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    (d / "Allrun").chmod(0o755)
    foam.write_manifest(d, "straight_pipe", case)
    return d
