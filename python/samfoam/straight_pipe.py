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
    target_yplus: float = 50.0  # y+ at the wall-adjacent cell centre: wall functions ~30-100, wall-resolved <= 1
    mesh_level: float = 1.0  # multiplies all cell counts (refinement studies)
    inner_square_ratio: float = 0.4  # half-width of the O-grid core square / R
    n_core: int = 10  # cells across the core square (level 1)
    n_radial: int = 12  # cells from core to wall (level 1)
    cells_per_d_axial: float = 8.0  # axial cells per diameter (level 1)
    end_iterations: int = 3000
    # "wall_functions": first cell fixed at target_yplus (sensitivity/screening mode; refinement
    # does not refine the wall cell). "wall_resolved": low-Re wall BCs, first cell scaled by
    # 1/mesh_level so that refinement covers every direction (Phase 4 plan, WP1).
    wall_treatment: str = "wall_functions"
    max_wall_growth: float = 1.25  # largest allowed cell-to-cell growth in the wall layer (wall_resolved)
    # Extra pressure planes (diameters from inlet) for a linear fit of p(z), and inlet/outlet flux
    # monitors; empty keeps the two-plane case of PR #1 unchanged.
    sample_planes_d: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        self.sample_planes_d = tuple(float(z) for z in self.sample_planes_d)

    @classmethod
    def mvp_wall_resolved(cls, **overrides) -> "PipeCase":
        """WP1 case: MVP upper operating point, 40 l/s in a 125 mm main (owner decision)."""
        params = dict(diameter=0.125, velocity=3.2595, wall_treatment="wall_resolved",
                      target_yplus=0.5, n_radial=30)
        params.update(overrides)
        return cls(**params)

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

    def n_cells(self) -> int:
        nc, nr, nz = self.counts()
        return (nc * nc + 4 * nc * nr) * nz

    def n_circumferential(self) -> int:
        """Wall faces around the circumference (four outer blocks of nc cells)."""
        return 4 * self.counts()[0]

    def mesh_area(self) -> float:
        """Cross-section area of the mesh: blockMesh puts the wall points on the circle, equally spaced
        in angle, and the faces between them are flat, so the section is a regular polygon."""
        n = self.n_circumferential()
        return 0.5 * n * self.radius ** 2 * math.sin(2.0 * math.pi / n)

    def mesh_perimeter(self) -> float:
        n = self.n_circumferential()
        return 2.0 * n * self.radius * math.sin(math.pi / n)

    def mesh_hydraulic_diameter(self) -> float:
        return 4.0 * self.mesh_area() / self.mesh_perimeter()

    def first_cell_height(self) -> float:
        """Wall-adjacent cell height giving target y+ at the cell centre (Colebrook friction velocity).
        Wall-resolved meshes divide it by mesh_level, so the wall layer is refined with the rest."""
        u_tau = friction_velocity(self.velocity, self.f_reference)
        h = 2.0 * wall_distance_for_yplus(self.target_yplus, u_tau, self.fluid.nu)
        return h / self.mesh_level if self.wall_treatment == "wall_resolved" else h

    def wall_growth_ratio(self) -> float:
        """Cell-to-cell growth ratio across the outer (wall) blocks of the O-grid."""
        _, nr, _ = self.counts()
        g = geometric_expansion(self.radius * (1.0 - self.inner_square_ratio), nr, self.first_cell_height())
        return g ** (1.0 / (nr - 1)) if nr > 1 else 1.0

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
        if self.sample_planes_d:
            if len(self.sample_planes_d) < 3:
                raise ValueError("a linear fit needs at least three sample planes")
            if any(not 0 < z < self.length_d for z in self.sample_planes_d):
                raise ValueError("sample planes must lie inside the pipe")
            if list(self.sample_planes_d) != sorted(set(self.sample_planes_d)):
                raise ValueError("sample planes must be distinct and increasing")
        if not 0.2 <= self.inner_square_ratio <= 0.6:
            raise ValueError("inner_square_ratio should be within 0.2-0.6")
        if self.re < 4000:
            raise ValueError(f"Re={self.re:.0f} is not turbulent; this case targets turbulent flow")
        if self.wall_treatment not in WALL_BCS:
            raise ValueError(f"wall_treatment must be one of {sorted(WALL_BCS)}")
        if self.wall_treatment == "wall_resolved":
            if self.target_yplus > 1.0:
                raise ValueError("wall_resolved needs target_yplus <= 1")
            if self.wall_growth_ratio() > self.max_wall_growth:
                raise ValueError(f"wall-layer growth {self.wall_growth_ratio():.3f} exceeds "
                                 f"{self.max_wall_growth}; increase n_radial")
        elif self.target_yplus < 30.0:
            raise ValueError("wall_functions needs target_yplus >= 30 (log layer)")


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


# Iterations between writes of the pressure-plane and flux monitors (writeControl timeStep).
MONITOR_WRITE_INTERVAL = 10


def _plane_function(name: str, z: float) -> str:
    return f"""    {name}
    {{
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        writeControl    timeStep;
        writeInterval   {MONITOR_WRITE_INTERVAL};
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


def sample_plane_name(z_d: float) -> str:
    """Function-object name of a sample plane, e.g. 30 D -> 'z030p0'."""
    return "z" + f"{z_d:05.1f}".replace(".", "p")


def _patch_flux_function(name: str, patch: str) -> str:
    return f"""    {name}
    {{
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        writeControl    timeStep;
        writeInterval   {MONITOR_WRITE_INTERVAL};
        log             false;
        writeFields     false;
        regionType      patch;
        name            {patch};
        operation       sum;
        fields          (phi);
    }}"""


def control_dict(case: PipeCase) -> str:
    z1 = case.plane1_d * case.diameter
    z2 = case.plane2_d * case.diameter
    extra = "".join(
        "\n" + _plane_function(sample_plane_name(z), z * case.diameter) for z in case.sample_planes_d)
    if case.sample_planes_d:
        extra += "\n" + _patch_flux_function("inletFlux", "inlet") + "\n" + _patch_flux_function("outletFlux", "outlet")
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
{_plane_function('plane2', z2)}{extra}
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


# Wall boundary conditions per wall treatment, checked against the OpenFOAM v2606 sources
# (documentation/WP1-LowRe-Wall-BCs-Verification.md):
# - kqRWallFunction is a zero-gradient wrapper for high-Re wall-function use;
# - omegaWallFunction fixes omega in the wall-adjacent cell; with the default 'stepwise' blending it
#   uses omega_vis = 6 nu / (beta1 y^2) when y+ (from k) is below yPlusLam, else the log value;
# - nutLowReWallFunction sets nut = 0 at the wall; nutkWallFunction applies the log law above yPlusLam.
WALL_BCS = {
    "wall_functions": {
        "k": "type kqRWallFunction; value uniform {k};",
        "omega": "type omegaWallFunction; value uniform {omega};",
        "nut": "type nutkWallFunction; value uniform 0;",
    },
    "wall_resolved": {
        "k": "type fixedValue; value uniform 0;",
        "omega": "type omegaWallFunction; blending stepwise; value uniform {omega};",
        "nut": "type nutLowReWallFunction; value uniform 0;",
    },
}


def _fields(case: PipeCase) -> dict[str, str]:
    k_in, omega_in = inlet_turbulence(case.velocity, case.diameter)
    u = case.velocity
    wall = {name: bc.format(k=f"{k_in:.9g}", omega=f"{omega_in:.9g}")
            for name, bc in WALL_BCS[case.wall_treatment].items()}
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
            "wall": wall["k"],
        }),
        "omega": foam.field("volScalarField", "omega", "[0 0 -1 0 0 0 0]", f"{omega_in:.9g}", {
            "inlet": f"type fixedValue; value uniform {omega_in:.9g};",
            "outlet": f"type inletOutlet; inletValue uniform {omega_in:.9g}; value uniform {omega_in:.9g};",
            "wall": wall["omega"],
        }),
        "nut": foam.field("volScalarField", "nut", "[0 2 -1 0 0 0 0]", "0", {
            "inlet": "type calculated; value uniform 0;",
            "outlet": "type calculated; value uniform 0;",
            "wall": wall["nut"],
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
        # Parallel: foam.run(cores=N) writes system/decomposeParDict first.
        "Allrun-parallel": "#!/bin/sh\nset -e\ncd \"${0%/*}\"\nnp=\"${1:?usage: Allrun-parallel <cores>}\"\n"
                           "blockMesh > log.blockMesh 2>&1\ncheckMesh > log.checkMesh 2>&1\n"
                           "decomposePar -force > log.decomposePar 2>&1\n"
                           "mpirun -np \"$np\" simpleFoam -parallel > log.simpleFoam 2>&1\n"
                           "reconstructPar -latestTime > log.reconstructPar 2>&1\n",
    }
    files.update({f"0/{name}": text for name, text in _fields(case).items()})
    for rel, text in files.items():
        path = d / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    (d / "Allrun").chmod(0o755)
    (d / "Allrun-parallel").chmod(0o755)
    foam.write_manifest(d, "straight_pipe", case)
    return d
