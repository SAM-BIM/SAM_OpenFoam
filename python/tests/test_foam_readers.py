# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""ASCII OpenFOAM readers and the wall-BC verification helpers (no OpenFOAM needed)."""
import math

import pytest

from samfoam import foam
from samfoam import verify_wall_bcs as vw

HEADER = """/*--------------------------------*- C++ -*----------------------------------*\\
\\*---------------------------------------------------------------------------*/
FoamFile
{
    version     2.0;
    format      ascii;
    class       volScalarField;
    object      omega;
}
"""


def _write_case(tmp_path, omega_cells, y_cells, k_wall="uniform 0", nut_wall="uniform 0", k_cells=1e-8):
    """Synthetic 3-cell case: faces 0-1 internal, faces 2-3 on 'wall' (owners 0 and 2)."""
    poly = tmp_path / "constant" / "polyMesh"
    poly.mkdir(parents=True)
    (poly / "owner").write_text(HEADER + "\n4\n(\n0\n1\n0\n2\n)\n")
    (poly / "boundary").write_text(HEADER + """
2
(
    inlet
    {
        type            patch;
        nFaces          0;
        startFace       2;
    }
    wall
    {
        type            wall;
        inGroups        1(wall);
        nFaces          2;
        startFace       2;
    }
)
""")
    t = tmp_path / "100"
    t.mkdir()

    def field(name, internal, wall):
        (t / name).write_text(HEADER + f"""
dimensions      [0 0 -1 0 0 0 0];
internalField   {internal};
boundaryField
{{
    inlet
    {{
        type            fixedValue;
        value           uniform 1;
    }}
    wall
    {{
        type            someType;
        value           {wall};
    }}
}}
""")

    lst = lambda vals: f"nonuniform List<scalar> \n{len(vals)}\n(\n" + "\n".join(map(repr, vals)) + "\n)\n"
    field("omega", lst(omega_cells), "uniform 5")
    field("wallDistance", lst(y_cells), "uniform 0")
    field("k", f"uniform {k_cells}", k_wall)
    field("nut", "uniform 0", nut_wall)
    (tmp_path / "log.simpleFoam").write_text("    patch wall y+ : min = 0.3, max = 0.9, average = 0.5\n")
    return tmp_path


def test_read_scalar_field_uniform_and_nonuniform(tmp_path):
    case = _write_case(tmp_path, [1.0, 2.0, 3.0], [0.1, 0.2, 0.3], nut_wall="nonuniform List<scalar> 2(0 0)")
    om = foam.read_scalar_field(case / "100" / "omega")
    assert om["internal"] == [1.0, 2.0, 3.0]
    assert om["boundary"]["wall"] == {"type": "someType", "value": 5.0}
    assert foam.read_scalar_field(case / "100" / "nut")["boundary"]["wall"]["value"] == [0.0, 0.0]


def test_read_patches_and_owner(tmp_path):
    case = _write_case(tmp_path, [1.0, 2.0, 3.0], [0.1, 0.2, 0.3])
    assert foam.read_patches(case)["wall"] == {"type": "wall", "nFaces": 2, "startFace": 2}
    assert foam.read_owner(case) == [0, 1, 0, 2]


def test_y_plus_lam_matches_openfoam_default():
    assert vw.y_plus_lam() == pytest.approx(11.53, abs=0.01)


def _omega_vis(nu, y):
    return 6.0 * nu / (vw.BETA1 * y ** 2)


def test_check_passes_on_consistent_fields(tmp_path):
    nu, y = 1.516e-5, [1e-4, 5e-3, 2e-4]
    case = _write_case(tmp_path, [_omega_vis(nu, v) for v in y], y)
    result = vw.check(case, nu=nu)
    assert result["passed"], result["checks"]
    assert result["wall_faces"] == 2 and result["wall_yplus"]["max"] == 0.9


def test_check_fails_on_wrong_omega_or_nonzero_wall_values(tmp_path):
    nu, y = 1.516e-5, [1e-4, 5e-3, 2e-4]
    omega = [_omega_vis(nu, v) for v in y]
    omega[2] *= 1.05  # wall cell 2 off by 5 %
    result = vw.check(_write_case(tmp_path / "a", omega, y), nu=nu)
    assert not result["checks"]["omega_matches_viscous_value"]
    result = vw.check(_write_case(tmp_path / "b", [_omega_vis(nu, v) for v in y], y, k_wall="uniform 1e-6"), nu=nu)
    assert not result["checks"]["k_wall_zero"]


def test_check_detects_log_branch(tmp_path):
    nu, y = 1.516e-5, [1e-2, 5e-3, 1e-2]
    # k large enough that y+_k = Cmu^0.25 y sqrt(k)/nu exceeds yPlusLam at the wall cells.
    case = _write_case(tmp_path, [_omega_vis(nu, v) for v in y], y, k_cells=1.0)
    assert not vw.check(case, nu=nu)["checks"]["all_cells_viscous_branch"]
    assert math.isfinite(vw.check(case, nu=nu)["yplus_k_max"])
