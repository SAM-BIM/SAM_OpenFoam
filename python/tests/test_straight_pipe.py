# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
import json
import re

import pytest

from samfoam import foam
from samfoam.straight_pipe import PipeCase, block_mesh_dict, geometric_expansion, write_case
from samfoam.validate_pipe import _case_from_dir, check, evaluate


def test_geometric_expansion_hits_first_cell():
    total, n, first = 0.06, 12, 0.002
    g = geometric_expansion(total, n, first)
    r = g ** (1 / (n - 1))
    assert first * (r ** n - 1) / (r - 1) == pytest.approx(total, rel=1e-9)


def test_geometric_expansion_uniform_when_cells_already_small():
    assert geometric_expansion(0.01, 10, 0.002) == 1.0


def test_block_mesh_topology():
    text = block_mesh_dict(PipeCase())
    assert text.count("hex (") == 5
    assert text.count("arc ") == 8
    for name in ("inlet", "outlet", "wall"):
        assert re.search(rf"^\s+{name}\s*$", text, re.M)
    # 16 vertices
    vblock = text.split("vertices")[1].split(");")[0]
    assert len(re.findall(r"^ +\(", vblock, re.M)) == 16


def test_first_cell_targets_wall_function_range():
    case = PipeCase()
    # D=0.2 m, v=5 m/s: wall cell a few millimetres for y+~50
    assert 1e-3 < case.first_cell_height() < 1e-2


def test_invalid_planes_rejected(tmp_path):
    with pytest.raises(ValueError):
        write_case(PipeCase(plane1_d=50, plane2_d=45), tmp_path)


def test_write_case_creates_complete_case(tmp_path):
    case = PipeCase(mesh_level=0.5, end_iterations=10)
    d = write_case(case, tmp_path / "c")
    for rel in ["system/blockMeshDict", "system/controlDict", "system/fvSchemes", "system/fvSolution",
                "constant/transportProperties", "constant/turbulenceProperties",
                "0/U", "0/p", "0/k", "0/omega", "0/nut", "Allrun", "samfoam_case.json"]:
        assert (d / rel).is_file(), rel
    manifest = json.loads((d / "samfoam_case.json").read_text())
    assert manifest["case_type"] == "straight_pipe"
    assert _case_from_dir(d).mesh_level == 0.5


def test_sampling_planes_use_point_and_normal_dict(tmp_path):
    # OpenFOAM v2606 aborts with "Entry 'pointAndNormalDict' not found" if point/normal
    # sit directly in the cuttingPlane dictionary (found on the first real run).
    d = write_case(PipeCase(mesh_level=0.5, end_iterations=10), tmp_path / "c")
    text = (d / "system" / "controlDict").read_text()
    assert text.count("pointAndNormalDict") == 2
    assert re.search(r"pointAndNormalDict\s*\{\s*point\s+\(0 0 8\);\s*normal\s+\(0 0 1\);", text)


def _fake_postprocessing(d, name, rows):
    p = d / "postProcessing" / name / "0"
    p.mkdir(parents=True)
    lines = ["# Time  areaAverage(p)"] + [f"{t} {v}" for t, v in rows]
    (p / "surfaceFieldValue.dat").write_text("\n".join(lines) + "\n")


def test_check_recovers_friction_factor_from_synthetic_output(tmp_path):
    case = PipeCase(end_iterations=100)
    d = write_case(case, tmp_path / "c")
    f = case.f_reference
    gap = (case.plane2_d - case.plane1_d) * case.diameter
    dp = f * gap / case.diameter * 0.5 * case.velocity ** 2  # kinematic
    its = range(10, 110, 10)
    _fake_postprocessing(d, "plane1", [(t, dp + 1.0) for t in its])
    _fake_postprocessing(d, "plane2", [(t, 1.0) for t in its])
    res = check(d)
    assert res.rel_error == pytest.approx(0.0, abs=1e-9)
    assert res.passed
    assert (d / "samfoam_result.json").is_file()


def test_evaluate_flags_unconverged_run():
    case = PipeCase()
    p1 = [(i, 1.0 + 0.01 * i) for i in range(1, 50)]
    p2 = [(i, 0.0) for i in range(1, 50)]
    assert not evaluate(case, p1, p2).passed


def test_read_surface_field_value_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        foam.read_surface_field_value(tmp_path, "plane1")


def test_estimated_yplus_in_wall_function_range_at_default_level():
    yp = PipeCase().estimated_wall_yplus()
    assert 30 <= yp <= 100


# ----- WP1: wall treatment modes --------------------------------------------------------------

def _wall_entry(case_dir, field_name):
    text = (case_dir / "0" / field_name).read_text()
    block = text[text.index("    wall\n"):]
    return block[: block.index("}")]


@pytest.mark.parametrize("mode,expected", [
    ("wall_functions", {"k": "kqRWallFunction", "omega": "omegaWallFunction", "nut": "nutkWallFunction"}),
    ("wall_resolved", {"k": "fixedValue", "omega": "omegaWallFunction", "nut": "nutLowReWallFunction"}),
])
def test_wall_bcs_per_mode(tmp_path, mode, expected):
    if mode == "wall_resolved":
        case = PipeCase.mvp_wall_resolved(end_iterations=10)
    else:
        case = PipeCase(mesh_level=0.5, end_iterations=10)
    d = write_case(case, tmp_path / mode)
    for field_name, bc in expected.items():
        assert f"type {bc};" in _wall_entry(d, field_name), field_name
    if mode == "wall_resolved":
        assert "value uniform 0;" in _wall_entry(d, "k")
        assert "blending stepwise;" in _wall_entry(d, "omega")


def test_wall_resolved_refines_the_wall_cell():
    base = PipeCase.mvp_wall_resolved()
    fine = PipeCase.mvp_wall_resolved(mesh_level=1.3)
    assert fine.first_cell_height() == pytest.approx(base.first_cell_height() / 1.3, rel=1e-12)
    assert fine.wall_growth_ratio() < base.wall_growth_ratio()
    # Systematic refinement of a geometric layer: growth ratio ~ base_growth ** (1/r).
    assert fine.wall_growth_ratio() == pytest.approx(base.wall_growth_ratio() ** (1 / 1.3), rel=2e-3)


def test_wall_functions_keep_the_wall_cell_fixed():
    assert PipeCase(mesh_level=1.3).first_cell_height() == pytest.approx(PipeCase().first_cell_height())


def test_mvp_wall_resolved_preset():
    case = PipeCase.mvp_wall_resolved()
    case.validate()
    assert case.re == pytest.approx(26876, abs=1)
    assert case.estimated_wall_yplus() == pytest.approx(0.5, rel=1e-6)
    assert case.wall_growth_ratio() <= case.max_wall_growth


@pytest.mark.parametrize("kwargs,message", [
    (dict(target_yplus=2.0), "target_yplus <= 1"),
    (dict(n_radial=10), "wall-layer growth"),
])
def test_wall_resolved_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        PipeCase.mvp_wall_resolved(**kwargs).validate()


def test_wall_functions_validation():
    with pytest.raises(ValueError, match="target_yplus >= 30"):
        PipeCase(target_yplus=5.0).validate()
    with pytest.raises(ValueError, match="wall_treatment"):
        PipeCase(wall_treatment="automatic").validate()
