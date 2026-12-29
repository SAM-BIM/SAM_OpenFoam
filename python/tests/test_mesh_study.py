# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""WP1 three-mesh study tooling (no OpenFOAM needed)."""
import json
import math
import shutil

import pytest

from samfoam import foam, mesh_study as ms
from samfoam.physics import colebrook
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


def _synthetic_case(tmp_path, f_true=0.0245, ub=3.25, imbalance=0.0, planes=ms.PILOT_PLANES_D, level=1.0,
                    yplus_max=0.9, drift=1e-5, checkmesh_ok=True, wall_ok=True, pilot=True, converged=True):
    """A finished case with synthetic function-object output. ``drift`` is the relative change of the
    pressure gradient over the last 10 samples."""
    case = ms.study_case(level, pilot=pilot)
    d = write_case(case, tmp_path / ms.level_name(level))
    area, dh = case.mesh_area(), case.mesh_hydraulic_diameter()
    grad = f_true * 0.5 * ub ** 2 / dh
    for zd in planes if pilot else ms.STUDY_PLANES_D:
        z = zd * case.diameter
        rows = [(it, 10.0 * (1 + 1e-3 / it) - grad * z * (1 + drift * (it - 300) / 90.0)) for it in range(10, 301, 10)]
        _write_dat(d, sample_plane_name(zd), rows, area)
    q = ub * area
    _write_dat(d, "inletFlux", [(300, -q)], area)
    _write_dat(d, "outletFlux", [(300, q * (1 + imbalance))], area)
    (d / "log.simpleFoam").write_text(
        "Time = 300\n\ntime step continuity errors : sum local = 1e-09, global = 1e-12, cumulative = 1e-10\n"
        f"    patch wall y+ : min = 0.3, max = {yplus_max}, average = 0.5\n"
        "ExecutionTime = 30.1 s  ClockTime = 31 s\n\n"
        + ("SIMPLE solution converged in 300 iterations\n" if converged else "End\n"))
    (d / "log.checkMesh").write_text("Mesh OK.\n" if checkmesh_ok else "Failed 1 mesh checks.\n")
    (d / "samfoam_wall_bc_check.json").write_text(json.dumps({"passed": wall_ok}))
    (d / "samfoam_timing.json").write_text(json.dumps({"completed": True, "case_hash": ms.case_hash(d),
                                                         "cores": 4, "solve_wall_s": 31.0}))
    return case, d


def _study(tmp_path, a=0.003, f_scale=1.0, overrides=None, kind="production"):
    """Three synthetic production meshes with f = f_ref (1 + a (h/h_fine)^2): monotonic, second order."""
    overrides = overrides or {}
    cases = [ms.study_case(lv) for lv in ms.STUDY_LEVELS]
    hs = [(c.mesh_area() * c.length / c.n_cells()) ** (1 / 3) for c in cases]
    for lv, c, h in zip(ms.STUDY_LEVELS, cases, hs):
        re_b = 3.25 * c.mesh_hydraulic_diameter() / c.fluid.nu
        f = colebrook(re_b, 0.0) * f_scale * (1 + a * (h / min(hs)) ** 2)
        _synthetic_case(tmp_path, f_true=f, level=lv, pilot=False, **overrides.get(lv, {}))
    return ms.evaluate_study(tmp_path, kind=kind)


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
    assert all(r["gates"].values()) and r["yplus_target_met"]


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
    (tmp_path / "study_summary.md").write_text("x")
    (tmp_path / ms.STUDY_FILE).write_text("{}")
    dest = ms.collect(tmp_path, tmp_path / "evidence", levels=(1.0,))
    got = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    assert got == ["L1p00/log.checkMesh", "L1p00/log.simpleFoam.tail.txt", "L1p00/samfoam_case.json",
                   "L1p00/samfoam_timing.json", "L1p00/samfoam_wall_bc_check.json", ms.STUDY_FILE,
                   "study_summary.md"]


def test_surface_header_reader(tmp_path):
    _write_dat(tmp_path, "inletFlux", [(10, -1.0)], 0.0122)
    assert foam.read_surface_field_header(tmp_path, "inletFlux") == {"Faces": 100, "Area": 0.0122}


# ----- review 2 of PR #4: case reuse, validation-gated extrapolation, WP1 acceptance gates -------------

def test_write_records_study_kind_and_levels(tmp_path):
    ms.write_study(tmp_path, pilot=True, levels=ms.STUDY_LEVELS)
    assert ms.read_study(tmp_path) == {"kind": "pilot", "levels": list(ms.STUDY_LEVELS)}
    ms.require_study(tmp_path, pilot=True, levels=ms.STUDY_LEVELS)


def test_production_write_refuses_a_pilot_folder(tmp_path, capsys):
    assert ms.main(["write", str(tmp_path), "--pilot"]) == 0
    before = (tmp_path / "L1p00" / "samfoam_case.json").read_text()
    for argv in (["write", str(tmp_path)], ["write", str(tmp_path), "--force"]):
        assert ms.main(argv) == 2
    assert "holds a pilot study" in capsys.readouterr().err
    assert (tmp_path / "L1p00" / "samfoam_case.json").read_text() == before  # nothing replaced


def test_pilot_write_refuses_a_production_folder(tmp_path):
    ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS)
    with pytest.raises(ms.StudyMismatch, match="production study"):
        ms.write_study(tmp_path, pilot=True, levels=ms.STUDY_LEVELS, force=True)


@pytest.mark.parametrize("action", ["run", "check"])
def test_run_and_check_refuse_the_other_study_kind(tmp_path, action, capsys):
    ms.write_study(tmp_path, pilot=True, levels=ms.STUDY_LEVELS)
    assert ms.main([action, str(tmp_path)]) == 2
    assert "holds a pilot study" in capsys.readouterr().err
    ms.write_study(tmp_path / "prod", pilot=False, levels=ms.STUDY_LEVELS)
    assert ms.main([action, str(tmp_path / "prod"), "--pilot"]) == 2


def test_run_and_check_refuse_a_folder_without_study_record(tmp_path):
    assert ms.main(["check", str(tmp_path)]) == 2


def test_require_study_refuses_a_pilot_case_inside_a_production_study(tmp_path):
    ms.write_study(tmp_path / "prod", pilot=False, levels=ms.STUDY_LEVELS)
    ms.write_study(tmp_path / "pilot", pilot=True, levels=ms.STUDY_LEVELS)
    shutil.rmtree(tmp_path / "prod" / "L1p31")
    shutil.copytree(tmp_path / "pilot" / "L1p31", tmp_path / "prod" / "L1p31")
    with pytest.raises(ms.StudyMismatch, match="L1p31"):
        ms.require_study(tmp_path / "prod", pilot=False, levels=ms.STUDY_LEVELS)


def test_require_study_refuses_other_levels(tmp_path):
    ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS)
    with pytest.raises(ms.StudyMismatch, match="levels"):
        ms.require_study(tmp_path, pilot=False, levels=(1.0, 1.31, 1.72))


def test_mismatched_case_needs_force_and_force_clears_stale_output(tmp_path):
    d = tmp_path / "L1p00"
    write_case(ms.study_case(1.0, pilot=True), d)  # a pilot case where a production case belongs
    (d / "postProcessing").mkdir()
    (d / "samfoam_timing.json").write_text("{}")
    with pytest.raises(ms.StudyMismatch, match="other parameters"):
        ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS)
    ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS, force=True)
    assert ms.case_matches(d, 1.0, pilot=False)
    assert not (d / "postProcessing").exists() and not (d / "samfoam_timing.json").exists()


def test_force_never_deletes_a_folder_that_is_not_a_case(tmp_path):
    d = tmp_path / "L1p00"
    d.mkdir()
    (d / "notes.txt").write_text("keep me")
    with pytest.raises(ms.StudyMismatch, match="not a samfoam case"):
        ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS, force=True)
    assert (d / "notes.txt").read_text() == "keep me"


def test_matching_legacy_cases_are_adopted(tmp_path):
    write_case(ms.study_case(1.0, pilot=True), tmp_path / "L1p00")
    ms.write_study(tmp_path, pilot=True, levels=ms.STUDY_LEVELS)
    assert ms.read_study(tmp_path)["kind"] == "pilot"


def test_completion_marker_is_tied_to_the_case(tmp_path):
    _, d = _synthetic_case(tmp_path)
    assert ms._done(d)
    manifest = json.loads((d / "samfoam_case.json").read_text())
    manifest["parameters"]["end_iterations"] += 1
    (d / "samfoam_case.json").write_text(json.dumps(manifest))
    assert not ms._done(d)
    with pytest.raises(ms.StudyMismatch, match="run record"):
        ms.evaluate_case(d)


def test_valid_study_reports_extrapolation_and_passes_acceptance(tmp_path):
    study = _study(tmp_path)
    assert study["validation"]["passed"]
    g = study["gci"]
    assert g["convergence"] == "monotonic" and g["p"] == pytest.approx(2.0, abs=0.05)
    assert g["extrapolation_allowed"] and g["phi_ext21"] is not None
    assert study["acceptance"]["passed"], study["acceptance"]["gates"]
    assert "WP1 acceptance: PASS" in ms.summary_markdown(study)


@pytest.mark.parametrize("bad, failed_gate", [
    (dict(yplus_max=1.6), "yplus_max_le_1p5"),
    (dict(checkmesh_ok=False), "checkmesh_ok"),
    (dict(wall_ok=False), "wall_bcs_pass"),
    (dict(converged=False), "converged"),
    (dict(imbalance=2e-3), "mass_imbalance_le_0p1pct"),
    (dict(drift=2e-3), "gradient_drift_le_0p1pct"),
])
def test_failed_mesh_validation_suppresses_extrapolation(tmp_path, bad, failed_gate):
    study = _study(tmp_path, overrides={1.31: bad})
    assert study["validation"]["failed_meshes"] == {"L1p31": [failed_gate]}
    assert not study["validation"]["passed"]
    for g in study["gci_by_quantity"].values():
        assert g["in_asymptotic_range"] and not g["extrapolation_allowed"]
        assert g["phi_ext21"] is None and g["e_ext21"] is None
    assert not study["acceptance"]["passed"]
    assert any("mesh validation failed" in n for n in study["notes"])


def test_iterative_drift_must_be_below_ten_percent_of_mesh_change(tmp_path):
    # Drift 8e-4 passes the 0.1 % drift gate but exceeds 10 % of the about 2e-3 mesh-to-mesh change.
    study = _study(tmp_path, overrides={lv: dict(drift=8e-4) for lv in ms.STUDY_LEVELS})
    v = study["validation"]
    assert v["per_mesh"] and not v["iterative_vs_mesh_ok"] and v["iterative_vs_mesh"]["ratio"] > 0.1
    assert study["gci"]["phi_ext21"] is None
    assert not study["acceptance"]["gates"]["drift_vs_mesh_change"]["passed"]


def test_iterative_criterion_passes_when_drift_is_small(tmp_path):
    study = _study(tmp_path, overrides={lv: dict(drift=1e-4) for lv in ms.STUDY_LEVELS})
    assert study["validation"]["iterative_vs_mesh_ok"]
    assert study["validation"]["iterative_vs_mesh"]["ratio"] < 0.1


def test_refinement_ratio_below_limit_fails_validation(tmp_path, monkeypatch):
    monkeypatch.setitem(ms.GATES, "min_ratio", 1.35)
    study = _study(tmp_path)
    assert not study["validation"]["refinement_ratio_ok"] and study["gci"]["phi_ext21"] is None
    assert not study["acceptance"]["gates"]["refinement_ratio"]["passed"]


def test_gate_f_against_colebrook(tmp_path):
    study = _study(tmp_path, f_scale=1.04)
    gates = study["acceptance"]["gates"]
    assert not gates["f_vs_colebrook_fine"]["passed"] and gates["gci_fine_f"]["passed"]
    assert not study["acceptance"]["passed"]


def test_gate_gci_on_f(tmp_path):
    # Large mesh dependence: still monotonic and second order, but GCI_fine above 2 %.
    study = _study(tmp_path, a=0.02, f_scale=0.98)
    gates = study["acceptance"]["gates"]
    assert study["gci"]["gci_fine21"] > 0.02 and not gates["gci_fine_f"]["passed"]


def test_gci_gate_fails_without_monotonic_convergence(tmp_path):
    for level, f in zip(ms.STUDY_LEVELS, (0.0247, 0.0250, 0.0248)):
        _synthetic_case(tmp_path, f_true=f, level=level)
    study = ms.evaluate_study(tmp_path)
    assert study["gci"]["convergence"] == "oscillatory"
    assert not study["acceptance"]["gates"]["gci_fine_f"]["passed"]


def test_yplus_between_target_and_limit_passes_but_is_listed(tmp_path):
    study = _study(tmp_path, overrides={1.0: dict(yplus_max=1.2)})
    assert study["acceptance"]["gates"]["yplus_max"]["passed"]
    assert study["acceptance"]["yplus_exceptions_to_document"] == ["L1p00"]


def test_pilot_geometry_fails_the_refinement_ratio(tmp_path):
    for level, f in zip(ms.STUDY_LEVELS, (0.0250, 0.0247, 0.0245)):
        _synthetic_case(tmp_path, f_true=f, level=level)
    study = ms.evaluate_study(tmp_path, kind="pilot")
    assert not study["validation"]["refinement_ratio_ok"] and study["gci"]["phi_ext21"] is None


def test_pilot_is_never_accepted(tmp_path):
    study = _study(tmp_path, kind="pilot")
    assert study["validation"]["passed"]
    assert not study["acceptance"]["gates"]["production_study"]["passed"]
    assert not study["acceptance"]["passed"]


def test_gates_match_the_plan():
    assert ms.GATES == {"f_vs_colebrook_fine": 0.03, "gci_fine_f": 0.02, "yplus_max": 1.5,
                        "mass_imbalance": 1e-3, "gradient_drift": 1e-3, "drift_vs_mesh_change": 0.10,
                        "min_ratio": 1.3}
    assert ms.P_RANGE == (0.5, 3.0)


# ----- review 3 of PR #4: drift needs >= 10 valid, time-aligned pressure samples ----------------------

def _dat_path(case_dir, name):
    return case_dir / "postProcessing" / name / "0" / "surfaceFieldValue.dat"


def _edit_rows(case_dir, name, edit):
    """Rewrite one monitor's data rows through ``edit(rows) -> rows`` (header kept)."""
    path = _dat_path(case_dir, name)
    lines = path.read_text().splitlines()
    head = [ln for ln in lines if ln.startswith("#")]
    rows = [(float(a), float(b)) for a, b in (ln.split() for ln in lines if ln and not ln.startswith("#"))]
    path.write_text("\n".join(head + [f"{t:g}\t{v!r}" for t, v in edit(rows)]) + "\n")


MID = sample_plane_name(ms.STUDY_PLANES_D[2])


def _study_with_edit(tmp_path, name, edit, level=1.31):
    """Valid production study, then one monitor of one mesh edited; returns the study and that mesh."""
    _study(tmp_path)  # writes the three meshes
    _edit_rows(tmp_path / ms.level_name(level), name, edit)
    study = ms.evaluate_study(tmp_path)
    return study, next(c for c in study["cases"] if c["mesh_level"] == level)


def _assert_rejected(study, case, reason):
    assert not case["pressure_history"]["complete"] and reason in case["pressure_history"]["reason"]
    assert case["gradient_drift"] is None
    assert not case["gates"]["pressure_history_complete"] and not case["gates"]["gradient_drift_le_0p1pct"]
    assert not study["validation"]["passed"] and study["validation"]["iterative_vs_mesh"]["ratio"] is None
    for g in study["gci_by_quantity"].values():
        assert g["phi_ext21"] is None and g["e_ext21"] is None and not g["extrapolation_allowed"]
    acc = study["acceptance"]
    assert not acc["passed"] and not acc["gates"]["gradient_drift"]["passed"]
    assert acc["gates"]["gradient_drift"]["value"] is None  # JSON-safe, never Infinity
    json.dumps(study, allow_nan=False)


def test_complete_history_gives_the_injected_drift(tmp_path):
    study = _study(tmp_path, overrides={lv: dict(drift=2e-4) for lv in ms.STUDY_LEVELS})
    for c in study["cases"]:
        assert c["pressure_history"]["complete"] and c["pressure_history"]["iterations"] == [210.0, 300.0]
        assert c["gradient_drift"] == pytest.approx(2e-4, rel=0.01)
    json.dumps(study, allow_nan=False)


@pytest.mark.parametrize("n_kept", [1, 5, 9])
def test_fewer_than_ten_samples_is_rejected(tmp_path, n_kept):
    # Every plane holds the same short history: aligned, but too short (the old code accepted it).
    _study(tmp_path)
    for zd in ms.STUDY_PLANES_D:
        _edit_rows(tmp_path / "L1p31", sample_plane_name(zd), lambda rows: rows[-n_kept:])
    study = ms.evaluate_study(tmp_path)
    case = next(c for c in study["cases"] if c["case_dir"] == "L1p31")
    _assert_rejected(study, case, f"{n_kept} samples, need at least 10")


def test_exactly_ten_aligned_samples_is_enough(tmp_path):
    _study(tmp_path)
    for zd in ms.STUDY_PLANES_D:
        _edit_rows(tmp_path / "L1p31", sample_plane_name(zd), lambda rows: rows[-10:])
    study = ms.evaluate_study(tmp_path)
    assert all(c["pressure_history"]["complete"] for c in study["cases"]) and study["validation"]["passed"]


def test_one_plane_with_a_shorter_history_is_rejected(tmp_path):
    study, case = _study_with_edit(tmp_path, MID, lambda rows: rows[-8:])
    _assert_rejected(study, case, "8 samples")


def test_time_shifted_plane_is_rejected(tmp_path):
    # Same count, offset by 5 iterations: index pairing (the old code) would have mixed iterations.
    study, case = _study_with_edit(tmp_path, MID, lambda rows: [(t + 5, v) for t, v in rows])
    _assert_rejected(study, case, "not time-aligned")


def test_missing_sample_inside_the_window_is_rejected(tmp_path):
    study, case = _study_with_edit(tmp_path, MID, lambda rows: [r for r in rows if r[0] != 250])
    _assert_rejected(study, case, "not time-aligned")


def test_plane_that_stops_early_is_rejected(tmp_path):
    study, case = _study_with_edit(tmp_path, MID, lambda rows: rows[:-1])
    _assert_rejected(study, case, "not time-aligned")


def test_non_finite_sample_in_the_window_is_rejected(tmp_path):
    study, case = _study_with_edit(tmp_path, MID, lambda rows: [(t, math.nan if t == 260 else v) for t, v in rows])
    _assert_rejected(study, case, "non-finite value at iteration 260")


def test_flux_monitor_not_at_the_final_iteration_is_rejected(tmp_path):
    study, case = _study_with_edit(tmp_path, "inletFlux", lambda rows: [(290.0, rows[-1][1])])
    _assert_rejected(study, case, "flux monitors end at iterations 290")


def test_restart_duplicates_keep_the_last_value(tmp_path):
    # A restart rewrites iteration 300 twice; the later value is the one kept, and the history stays complete.
    hist = {"p": [(float(t), 1.0) for t in range(10, 301, 10)] + [(300.0, 2.0)]}
    iters, tails = ms.aligned_history(hist)
    assert len(iters) == 10 and iters[-1] == 300.0 and tails["p"][-1] == 2.0


def test_incomplete_history_still_writes_a_report(tmp_path, monkeypatch):
    _study(tmp_path)
    ms.write_study(tmp_path, pilot=False, levels=ms.STUDY_LEVELS)  # adopts the matching synthetic cases
    _edit_rows(tmp_path / "L1p00", MID, lambda rows: rows[-3:])
    monkeypatch.setattr(ms, "check_wall", lambda d: None)  # keep the synthetic wall results (no fields)
    assert ms.main(["check", str(tmp_path)]) == 1
    result = json.loads((tmp_path / "study_result.json").read_text())
    assert result["validation"]["failed_meshes"]["L1p00"] == ["pressure_history_complete", "gradient_drift_le_0p1pct"]
    row = next(ln for ln in (tmp_path / "study_summary.md").read_text().splitlines() if ln.startswith("| L1p00"))
    assert row.split("|")[10].strip() == "-"  # drift column: not assessed


# ----- review 4 of PR #4: no gaps at the write interval; final sample at the last scheduled write -------

def _all_monitors(case_dir, edit, include_flux=False):
    names = [sample_plane_name(zd) for zd in ms.STUDY_PLANES_D] + (["inletFlux", "outletFlux"] if include_flux else [])
    for name in names:
        _edit_rows(case_dir, name, edit)


def _assert_suppressed(study):
    assert not study["validation"]["passed"] and not study["acceptance"]["passed"]
    for g in study["gci_by_quantity"].values():
        assert g["phi_ext21"] is None and g["e_ext21"] is None and not g["extrapolation_allowed"]


def test_gpt_repro_1_disturbance_removed_from_every_plane_is_rejected(tmp_path):
    # A 1 % disturbance at iteration 260 on every plane fails acceptance through the drift gates ...
    _study(tmp_path)
    case_dir = tmp_path / "L1p31"
    _all_monitors(case_dir, lambda rows: [(t, v * 1.01 if t == 260 else v) for t, v in rows])
    disturbed = ms.evaluate_study(tmp_path)
    assert not disturbed["acceptance"]["passed"]
    # ... and deleting iteration 260 from every plane (still time-aligned) must not restore a pass.
    _all_monitors(case_dir, lambda rows: [r for r in rows if r[0] != 260])
    study = ms.evaluate_study(tmp_path)
    case = next(c for c in study["cases"] if c["case_dir"] == "L1p31")
    _assert_rejected(study, case, "not consecutive at the write interval 10: gap 250-270")
    _assert_suppressed(study)


def test_gpt_repro_2_monitors_truncated_before_solver_end_are_rejected(tmp_path):
    # Every pressure plane and both flux monitors stop at 150; the solver ran to 300.
    _study(tmp_path)
    _all_monitors(tmp_path / "L1p31", lambda rows: [r for r in rows if r[0] <= 150])
    for name in ("inletFlux", "outletFlux"):  # the synthetic flux monitors hold their final row only
        _edit_rows(tmp_path / "L1p31", name, lambda rows: [(150.0, rows[-1][1])])
    inlet = _dat_path(tmp_path / "L1p31", "inletFlux")
    study = ms.evaluate_study(tmp_path)
    case = next(c for c in study["cases"] if c["case_dir"] == "L1p31")
    assert inlet.read_text().strip().splitlines()[-1].startswith("150")
    _assert_rejected(study, case, "latest scheduled write at or before the solver's final iteration 300 is 300")
    assert case["pressure_history"]["solver_final_iteration"] == 300
    _assert_suppressed(study)


def _converge_at(case_dir, iteration):
    log = case_dir / "log.simpleFoam"
    log.write_text(log.read_text().replace("converged in 300 iterations", f"converged in {iteration} iterations"))


def test_convergence_between_writes_uses_the_previous_write(tmp_path):
    # The pilot case: the solver converges at 245, the monitors last wrote at 240.
    _study(tmp_path)
    for lv in ms.STUDY_LEVELS:
        d = tmp_path / ms.level_name(lv)
        _all_monitors(d, lambda rows: [r for r in rows if r[0] <= 240], include_flux=False)
        _edit_rows(d, "inletFlux", lambda rows: [(240.0, rows[-1][1])])
        _edit_rows(d, "outletFlux", lambda rows: [(240.0, rows[-1][1])])
        _converge_at(d, 245)
    study = ms.evaluate_study(tmp_path)
    for c in study["cases"]:
        h = c["pressure_history"]
        assert h["complete"], h["reason"]
        assert h["iterations"] == [150.0, 240.0] and h["expected_final_sample"] == 240
    assert study["validation"]["passed"] and study["gci"]["extrapolation_allowed"]


def test_convergence_at_a_write_needs_that_write(tmp_path):
    # Converged at 250 with monitors ending at 240: the write at 250 is missing.
    _study(tmp_path)
    d = tmp_path / "L1p31"
    _all_monitors(d, lambda rows: [r for r in rows if r[0] <= 240])
    _edit_rows(d, "inletFlux", lambda rows: [(240.0, rows[-1][1])])
    _edit_rows(d, "outletFlux", lambda rows: [(240.0, rows[-1][1])])
    _converge_at(d, 250)
    study = ms.evaluate_study(tmp_path)
    case = next(c for c in study["cases"] if c["case_dir"] == "L1p31")
    _assert_rejected(study, case, "final iteration 250 is 250")


def test_run_to_end_time_uses_the_last_iteration(tmp_path):
    study = _study(tmp_path, overrides={lv: dict(converged=False) for lv in ms.STUDY_LEVELS})
    for c in study["cases"]:
        assert c["pressure_history"]["complete"] and c["pressure_history"]["solver_final_iteration"] == 300.0
    assert not study["validation"]["passed"]  # not converged is still a failed gate
    assert all(c["gates"]["converged"] is False for c in study["cases"])


def test_log_without_iterations_is_rejected(tmp_path):
    _study(tmp_path)
    (tmp_path / "L1p31" / "log.simpleFoam").write_text("    patch wall y+ : min = 0.3, max = 0.9, average = 0.5\n")
    study = ms.evaluate_study(tmp_path)
    case = next(c for c in study["cases"] if c["case_dir"] == "L1p31")
    _assert_rejected(study, case, "solver log gives no final iteration")


def test_shared_gap_is_rejected_by_the_history_reader():
    rows = [(float(t), 1.0) for t in range(10, 301, 10) if t != 260]
    with pytest.raises(ValueError, match="gap 250-270"):
        ms.aligned_history({"a": rows, "b": list(rows)})


def test_monitor_interval_is_the_one_written_to_the_case():
    text = control_dict(ms.study_case(1.0))
    assert text.count(f"writeInterval   {ms.MONITOR_WRITE_INTERVAL};") == len(ms.STUDY_PLANES_D) + 2 + 2
