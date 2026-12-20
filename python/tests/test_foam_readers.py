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


def _write_case(tmp_path, omega_cells, y_cells, k_wall="uniform 0", nut_wall="uniform 0", k_cells=1e-8,
                omega_wall="uniform 5", note=None, k_internal=None):
    """Synthetic 3-cell case: faces 0-1 internal, faces 2-3 on 'wall' (owners 0 and 2).
    ``note`` adds OpenFOAM's owner note (nCells etc.); without it the cell count is max(owner) + 1."""
    poly = tmp_path / "constant" / "polyMesh"
    poly.mkdir(parents=True)
    owner_header = HEADER if note is None else HEADER.replace("    object      omega;",
                                                               f'    note        "{note}";\n    object      owner;')
    (poly / "owner").write_text(owner_header + "\n4\n(\n0\n1\n0\n2\n)\n")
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
    field("omega", lst(omega_cells), omega_wall)
    field("wallDistance", lst(y_cells), "uniform 0")
    field("k", k_internal or f"uniform {k_cells}", k_wall)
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


# ----- review of PR #4: reject non-finite values and incomplete lists ------------------------------

NU = 1.516e-5
Y = [1e-4, 5e-3, 2e-4]
GOOD_OMEGA = [6.0 * NU / (vw.BETA1 * v ** 2) for v in Y]


def _lst(vals):
    return f"nonuniform List<scalar> {len(vals)}(" + " ".join(map(str, vals)) + ")"


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf", "-nan"])
def test_check_rejects_non_finite_cell_values(tmp_path, bad):
    omega = [repr(v) for v in GOOD_OMEGA]
    omega[1] = bad
    case = _write_case(tmp_path, GOOD_OMEGA, Y)
    text = (case / "100" / "omega").read_text()
    start = text.index("internalField")
    end = text.index(";", start)
    (case / "100" / "omega").write_text(text[:start] + "internalField   nonuniform List<scalar> 3(" +
                                        " ".join(omega) + ")" + text[end:])
    with pytest.raises(vw.FieldDataError, match="non-finite"):
        vw.check(case, nu=NU)


@pytest.mark.parametrize("field_kw", [
    dict(k_wall="uniform nan"),
    dict(nut_wall="nonuniform List<scalar> 2(0 inf)"),
    dict(omega_wall="uniform inf"),
    dict(k_internal="uniform nan"),
])
def test_check_rejects_non_finite_wall_or_uniform_values(tmp_path, field_kw):
    with pytest.raises(vw.FieldDataError, match="non-finite"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA, Y, **field_kw), nu=NU)


def test_check_rejects_non_finite_wall_distance(tmp_path):
    with pytest.raises(vw.FieldDataError, match="non-finite"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA, [1e-4, float("nan"), 2e-4]), nu=NU)


def test_check_rejects_incomplete_cell_list(tmp_path):
    # A self-consistent list (count 2, two values) that is one value short for the 3-cell mesh.
    with pytest.raises(vw.FieldDataError, match="2 values for 3 cells"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA[:2], Y), nu=NU)


def test_check_rejects_incomplete_list_against_owner_note(tmp_path):
    # The mesh note says 4 cells; the fields hold 3 values each.
    case = _write_case(tmp_path, GOOD_OMEGA, Y, note="nPoints:8 nCells:4 nFaces:4 nInternalFaces:2")
    with pytest.raises(vw.FieldDataError, match="3 values for 4 cells"):
        vw.check(case, nu=NU)


def test_check_uses_owner_note_when_consistent(tmp_path):
    case = _write_case(tmp_path, GOOD_OMEGA, Y, note="nPoints:8 nCells:3 nFaces:4 nInternalFaces:2")
    assert foam.read_mesh_counts(case) == {"nPoints": 8, "nCells": 3, "nFaces": 4, "nInternalFaces": 2}
    assert vw.check(case, nu=NU)["passed"]


@pytest.mark.parametrize("field_kw", [
    dict(k_wall="nonuniform List<scalar> 1(0)"),
    dict(nut_wall="nonuniform List<scalar> 3(0 0 0)"),
    dict(omega_wall=_lst([1.0])),
])
def test_check_rejects_wall_list_of_wrong_length(tmp_path, field_kw):
    with pytest.raises(vw.FieldDataError, match="wall faces"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA, Y, **field_kw), nu=NU)


def test_check_rejects_missing_wall_value(tmp_path):
    case = _write_case(tmp_path, GOOD_OMEGA, Y)
    text = (case / "100" / "k").read_text()
    wall_block = text[text.index("    wall\n"):]
    (case / "100" / "k").write_text(text.replace(wall_block, wall_block.replace("value           uniform 0;", "", 1)))
    with pytest.raises(vw.FieldDataError, match="no value entry"):
        vw.check(case, nu=NU)


def test_check_rejects_zero_wall_distance(tmp_path):
    with pytest.raises(vw.FieldDataError, match="non-positive"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA, [0.0, 5e-3, 2e-4]), nu=NU)


@pytest.mark.parametrize("nu", [0.0, -1e-5, float("nan"), float("inf")])
def test_check_rejects_bad_viscosity(tmp_path, nu):
    with pytest.raises(vw.FieldDataError, match="nu must be"):
        vw.check(_write_case(tmp_path, GOOD_OMEGA, Y), nu=nu)


def test_reader_rejects_truncated_list(tmp_path):
    case = _write_case(tmp_path, GOOD_OMEGA, Y)
    path = case / "100" / "omega"
    text = path.read_text()
    # Count says 3, two values present: the parser must refuse rather than return a short list.
    path.write_text(text.replace("List<scalar> \n3\n(", "List<scalar> \n3\n(\n", 1).replace(
        "\n" + repr(GOOD_OMEGA[2]) + "\n", "\n", 1))
    with pytest.raises(ValueError, match="list length 2 != 3"):
        foam.read_scalar_field(path)


def test_reader_rejects_unterminated_list(tmp_path):
    path = tmp_path / "omega"
    path.write_text(HEADER + "internalField nonuniform List<scalar> 3(1 2 3\n")
    with pytest.raises(ValueError, match="unterminated"):
        foam.read_scalar_field(path)


def test_reader_rejects_binary_fields(tmp_path):
    path = tmp_path / "omega"
    path.write_text(HEADER.replace("format      ascii;", "format      binary;") + "internalField uniform 1;\n")
    with pytest.raises(ValueError, match="binary"):
        foam.read_scalar_field(path)


def test_cli_reports_rejected_data_as_failure(tmp_path, monkeypatch, capsys):
    case = _write_case(tmp_path, GOOD_OMEGA[:2], Y)
    monkeypatch.setattr(vw, "smoke_case", lambda: type("C", (), {"fluid": type("F", (), {"nu": NU})()})())
    assert vw.main(["check", str(case)]) == 1
    import json
    out = json.loads((case / "samfoam_wall_bc_check.json").read_text())
    assert out["passed"] is False and "FieldDataError" in out["error"]
    assert "FAIL" in capsys.readouterr().out
