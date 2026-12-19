# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""WP1 three-mesh study tooling (no OpenFOAM needed)."""
import json
import math

import pytest

from samfoam import foam, mesh_study as ms
from samfoam.straight_pipe import PipeCase, control_dict, sample_plane_name, write_case


# ----- Celik et al. (2008) ------------------------------------------------------------------------

def test_gci_reproduces_celik_2008_table1_example():
    # Celik et al. (2008), Table 1, phi = dimensionless reattachment length, 2-D grids of 18 000, 8 000
    # and 4 500 cells: p = 1.53, phi_ext21 = 6.1685, e_a21 = 1.5 %, e_ext21 = 1.7 %, GCI_fine21 = 2.2 %.
    h = tuple(n ** -0.5 for n in (18000, 8000, 4500))
    g = ms.gci_celik(h, (6.063, 5.972, 5.863))
    assert g["convergence"] == "monotonic"
    assert g["r21"] == pytest.approx(1.5) and g["r32"] == pytest.approx(4 / 3)
    assert g["p"] == pytest.approx(1.53, abs=0.005)
    assert g["phi_ext21"] == pytest.approx(6.1685, abs=5e-4)
    assert g["e_a21"] == pytest.approx(0.015, abs=5e-4)
    assert g["e_ext21"] == pytest.approx(0.017, abs=5e-4)
    assert g["gci_fine21"] == pytest.approx(0.022, abs=5e-4)
    assert g["in_asymptotic_range"]


def test_gci_recovers_exact_order_of_a_synthetic_solution():
    h = (1.0, 1.3, 1.69)
    g = ms.gci_celik(h, tuple(0.024 + 1e-4 * hi ** 2 for hi in h))
    assert g["p"] == pytest.approx(2.0, abs=1e-9)
    assert g["phi_ext21"] == pytest.approx(0.024, abs=1e-12)
    # GCI_32 / (r^p GCI_21) = phi1/phi2 exactly for a power law: the relative errors use different bases.
    assert g["asymptotic_ratio"] == pytest.approx(g_ratio := (0.024 + 1e-4) / (0.024 + 1e-4 * 1.69), rel=1e-9)
    assert g["in_asymptotic_range"] and abs(g_ratio - 1) < 0.01


@pytest.mark.parametrize("phi, kind", [((1.0, 1.1, 1.05), "oscillatory"), ((1.0, 1.1, 1.15), "divergent"),
                                       ((1.0, 1.0, 1.1), "indeterminate")])
def test_gci_reports_no_order_without_monotonic_convergence(phi, kind):
    g = ms.gci_celik((1.0, 1.3, 1.69), phi)
    assert g["convergence"] == kind
    assert g["p"] is None and g["phi_ext21"] is None and g["gci_fine21"] is None


def test_gci_withholds_extrapolation_outside_asymptotic_range():
    # Monotonic, but the observed order (about 17.6) is far outside the expected 1-2: GCI is
    # reported, the Richardson value is not.
    g = ms.gci_celik((1.0, 1.3, 1.69), (1.0, 1.0001, 1.0101))
    assert g["convergence"] == "monotonic" and g["gci_fine21"] is not None
    assert g["p"] > ms.P_RANGE[1] and not g["in_asymptotic_range"]
    assert g["phi_ext21"] is None and g["e_ext21"] is None


@pytest.mark.parametrize("h", [(1.3, 1.0, 1.69), (1.0, 1.0, 1.3), (0.0, 1.3, 1.69)])
def test_gci_requires_fine_to_coarse_order(h):
    with pytest.raises(ValueError):
        ms.gci_celik(h, (1.0, 1.1, 1.2))


def test_gci_rejects_non_finite():
    with pytest.raises(ValueError, match="non-finite"):
        ms.gci_celik((1.0, 1.3, 1.69), (1.0, float("nan"), 1.2))


# ----- study definition ---------------------------------------------------------------------------

def test_study_levels_meet_the_refinement_ratio_after_rounding():
    rows = ms.plan_rows()
    assert [r["name"] for r in rows] == ["L1p00", "L1p31", "L1p71"]
    assert all(r["ratio_to_previous"] >= ms.MIN_RATIO for r in rows[1:])
    assert ms.refinement_warnings(rows) == []
    assert all(r["est_wall_yplus"] <= 1.0 and r["wall_growth"] <= 1.25 for r in rows)
    assert [r["cells"] for r in rows] == [624000, 1381913, 3084497]


def test_naive_levels_are_flagged():
    assert ms.refinement_warnings(ms.plan_rows((1.0, 1.3, 1.69)))


def test_write_refuses_study_levels_below_ratio(tmp_path, capsys):
    assert ms.main(["write", str(tmp_path / "s"), "--levels", "1", "1.3", "1.69"]) == 2
    assert not (tmp_path / "s").exists()


def test_study_case_geometry_and_planes():
    c = ms.study_case(1.0)
    assert (c.diameter, c.velocity, c.length_d) == (0.125, 3.2595, 60.0)
    assert c.sample_planes_d == ms.STUDY_PLANES_D and c.wall_treatment == "wall_resolved"
    pilot = ms.study_case(1.0, pilot=True)
    assert pilot.length_d == 10.0 and max(pilot.sample_planes_d) < pilot.length_d


# ----- generator additions ------------------------------------------------------------------------

def test_mesh_section_is_the_inscribed_polygon():
    c = PipeCase.mvp_wall_resolved()
    n = c.n_circumferential()
    assert n == 40
    assert c.mesh_area() == pytest.approx(math.pi * c.radius ** 2 * math.sin(2 * math.pi / n) / (2 * math.pi / n))
    assert c.mesh_area() < math.pi * c.radius ** 2 and c.mesh_perimeter() < math.pi * c.diameter
    assert c.mesh_hydraulic_diameter() == pytest.approx(c.diameter * math.cos(math.pi / n))


def test_sample_planes_and_flux_monitors_in_control_dict():
    text = control_dict(ms.study_case(1.0))
    for z in ms.STUDY_PLANES_D:
        assert f"    {sample_plane_name(z)}\n" in text
        assert f"point   (0 0 {z * 0.125:.9g});" in text
    assert "inletFlux" in text and "outletFlux" in text and "fields          (phi);" in text


def test_two_plane_case_is_unchanged_without_sample_planes():
    text = control_dict(PipeCase())
    assert "inletFlux" not in text and "z0" not in text


@pytest.mark.parametrize("planes", [(30.0, 40.0), (30.0, 30.0, 40.0), (40.0, 30.0, 50.0), (30.0, 40.0, 70.0)])
def test_sample_plane_validation(planes):
    with pytest.raises(ValueError):
        ms.study_case(1.0, sample_planes_d=planes).validate()


def test_write_case_adds_parallel_script(tmp_path):
    d = write_case(ms.study_case(1.0, pilot=True), tmp_path / "c")
    script = (d / "Allrun-parallel").read_text()
    assert "decomposePar" in script and 'mpirun -np "$np" simpleFoam -parallel' in script
    assert "reconstructPar -latestTime" in script
    manifest = json.loads((d / "samfoam_case.json").read_text())
    assert PipeCase(**{k: v for k, v in manifest["parameters"].items() if k != "fluid"}).sample_planes_d \
        == ms.PILOT_PLANES_D


def test_parallel_run_writes_decomposition_and_calls_script(tmp_path, monkeypatch):
    (tmp_path / "system").mkdir()
    calls = []
    monkeypatch.setattr(foam, "run_script", lambda case_dir, script, **kw: calls.append((script, kw)))
    foam.run(tmp_path, mode="docker", cores=6)
    assert "numberOfSubdomains 6;" in (tmp_path / "system" / "decomposeParDict").read_text()
    assert calls[0][0] == "sh ./Allrun-parallel 6" and calls[0][1]["shm_size"] == "2g"
    with pytest.raises(ValueError):
        foam.run(tmp_path, cores=0)


def test_docker_command_for_parallel_runs(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(foam.shutil, "which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(foam.subprocess, "run", lambda cmd, **kw: seen.setdefault("cmd", cmd))
    foam.run_script(tmp_path, "./Allrun-parallel 4", mode="docker", shm_size="2g")
    cmd = seen["cmd"]
    assert "--shm-size=2g" in cmd and "OMPI_ALLOW_RUN_AS_ROOT=1" in cmd and "HOME=/tmp" in cmd


# ----- post-processing ----------------------------------------------------------------------------

def test_linear_fit_exact_line():
    fit = ms.linear_fit([1.0, 2.0, 3.0, 4.0], [5.0, 3.0, 1.0, -1.0])
    assert fit["slope"] == pytest.approx(-2.0) and fit["intercept"] == pytest.approx(7.0)
    assert fit["r2"] == pytest.approx(1.0) and fit["max_abs_residual"] == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError):
        ms.linear_fit([1.0, 2.0], [1.0, 2.0])


def _write_dat(case_dir, name, rows, area=None):
    d = case_dir / "postProcessing" / name / "0"
    d.mkdir(parents=True)
    head = f"# Region type : sampledSurface {name}\n# Faces : 100\n# Area : {area!r}\n# Scale factor : 1\n# Time\tvalue\n"
    (d / "surfaceFieldValue.dat").write_text(head + "".join(f"{t}\t{v!r}\n" for t, v in rows))


def _synthetic_case(tmp_path, f_true=0.0245, ub=3.25, imbalance=0.0, planes=ms.PILOT_PLANES_D, level=1.0):
    case = ms.study_case(level, pilot=True)
    d = write_case(case, tmp_path / ms.level_name(level))
    area, dh = case.mesh_area(), case.mesh_hydraulic_diameter()
    grad = f_true * 0.5 * ub ** 2 / dh
    for zd in planes:
        z = zd * case.diameter
        p = 10.0 - grad * z
        _write_dat(d, sample_plane_name(zd), [(it, p * (1 + 1e-3 / it)) for it in range(10, 301, 10)], area)
    q = ub * area
    _write_dat(d, "inletFlux", [(300, -q)], area)
    _write_dat(d, "outletFlux", [(300, q * (1 + imbalance))], area)
    (d / "log.simpleFoam").write_text(
        "Time = 300\n\ntime step continuity errors : sum local = 1e-09, global = 1e-12, cumulative = 1e-10\n"
        "    patch wall y+ : min = 0.3, max = 0.9, average = 0.5\n"
        "ExecutionTime = 30.1 s  ClockTime = 31 s\n\nSIMPLE solution converged in 300 iterations\n")
    return case, d


def test_evaluate_case_recovers_friction_factor_on_hydraulic_basis(tmp_path):
    case, d = _synthetic_case(tmp_path, f_true=0.0245, ub=3.25, imbalance=1e-7)
    r = ms.evaluate_case(d)
    assert r["f"] == pytest.approx(0.0245, rel=1e-5)  # last samples carry a 3e-6 iterative offset
    assert r["u_bulk"] == pytest.approx(3.25, rel=1e-12)
    assert r["hydraulic_diameter"] == pytest.approx(case.mesh_hydraulic_diameter(), rel=1e-12)
    assert r["mass_imbalance"] == pytest.approx(1e-7, rel=1e-6)
    assert r["fit"]["r2"] == pytest.approx(1.0)
    assert r["re_bulk"] == pytest.approx(3.25 * r["hydraulic_diameter"] / case.fluid.nu)
    assert r["gradient_drift"] < 1e-4
    assert r["solver"]["converged_iterations"] == 300 and r["solver"]["wall_yplus"]["max"] == 0.9
    assert r["gates"] == {"yplus_max_le_1": True, "converged": True, "wall_bcs_pass": False}


def test_evaluate_case_rejects_non_finite_or_reversed_flux(tmp_path):
    _, d = _synthetic_case(tmp_path)
    _write_dat_overwrite = d / "postProcessing" / "inletFlux" / "0" / "surfaceFieldValue.dat"
    text = _write_dat_overwrite.read_text()
    _write_dat_overwrite.write_text(text.rsplit("\n", 2)[0] + "\n300\tnan\n")
    with pytest.raises(ValueError, match="non-finite"):
        ms.evaluate_case(d)
    _write_dat_overwrite.write_text(text.replace("\t-", "\t"))
    with pytest.raises(ValueError, match="inflow"):
        ms.evaluate_case(d)


def test_evaluate_study_runs_gci_across_three_meshes(tmp_path):
    for level, f in zip(ms.STUDY_LEVELS, (0.0250, 0.0247, 0.0245)):  # coarse to fine
        _synthetic_case(tmp_path, f_true=f, level=level)
    study = ms.evaluate_study(tmp_path)
    assert [c["mesh_level"] for c in study["cases"]] == list(ms.STUDY_LEVELS)
    assert study["gci"]["convergence"] == "monotonic"
    assert set(study["gci_by_quantity"]) == {"f", "dpdx"}
    md = ms.summary_markdown(study)
    assert "Celik GCI on f" in md and "L1p71" in md


def test_collect_copies_small_files_only(tmp_path):
    _, d = _synthetic_case(tmp_path)
    (d / "samfoam_timing.json").write_text("{}")
    (tmp_path / "study_summary.md").write_text("x")
    dest = ms.collect(tmp_path, tmp_path / "evidence", levels=(1.0,))
    got = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    assert got == ["L1p00/log.simpleFoam.tail.txt", "L1p00/samfoam_case.json", "L1p00/samfoam_timing.json",
                   "study_summary.md"]


def test_surface_header_reader(tmp_path):
    _write_dat(tmp_path, "inletFlux", [(10, -1.0)], 0.0122)
    assert foam.read_surface_field_header(tmp_path, "inletFlux") == {"Faces": 100, "Area": 0.0122}
