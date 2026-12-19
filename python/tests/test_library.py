# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Fitting library contract: schema, library rules, store separation and the K convention."""
import copy
import json
import math
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

from samfoam import library as lib
from samfoam import physics as ph

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "library" / "examples"
GEN_EXAMPLE = EXAMPLES / "generated" / "example.straight-segment.cfd-pr1.json"
APP_EXAMPLE = EXAMPLES / "approved" / "example.sudden-expansion.borda-carnot.json"

# MVP upper operating point (owner decision): 40 l/s in a 125 mm main.
D_MVP, U_MVP, NU = 0.125, 3.2595, 1.516e-5


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _problems(record):
    with pytest.raises(lib.RecordError) as exc:
        lib.validate_record(record)
    return " | ".join(exc.value.problems)


def _store_record():
    """The approved example turned into a record that a store may hold (synthetic test data)."""
    r = _load(APP_EXAMPLE)
    r.pop("example")
    r["id"] = "test.sudden-expansion"
    r["status"] = {"state": "approved", "reviewed_by": "test", "date": "2026-12-19", "evidence": "test"}
    return r


def _tee_record():
    r = _store_record()
    r["id"] = "test.tee"
    r.pop("formula", None)
    r["fitting"].update(type="tee_dividing", parameters={"branch_area_ratio": 0.64})
    r["validity"] = {"reynolds": {"min": 1e4, "max": 1e5}, "reynolds_justification": "test",
                     "flow_ratio": {"min": 0.3, "max": 0.3},
                     "parameters": {"branch_area_ratio": {"min": 0.64, "max": 0.64}}}
    r["flow"]["flow_ratio"] = 0.3
    r["coefficient"]["path"] = "branch"
    r["convention"]["reference_velocity"] = "combined_flow"
    return r


# ----- schema and examples ---------------------------------------------------------------------

def test_schema_is_a_valid_draft_2020_12_schema():
    jsonschema.Draft202012Validator.check_schema(lib.load_schema())


def test_schema_ships_inside_the_package():
    assert lib.SCHEMA_PATH.is_file() and lib.SCHEMA_PATH.parent.parent.name == "samfoam"


@pytest.mark.parametrize("path", [GEN_EXAMPLE, APP_EXAMPLE])
def test_example_records_are_valid(path):
    record = _load(path)
    lib.validate_record(record)
    assert record["example"] is True
    assert record["convention"]["k_definition"] == "excess"


def test_generated_example_matches_pr1_evidence():
    """Extraction check uses the case's own measured f (K_excess = 0); physical agreement with
    Colebrook is a separate check and is not part of K."""
    record = _load(GEN_EXAMPLE)
    ev = _load(REPO / "documentation" / "straight-pipe-evidence" / "mesh-0.75" / "samfoam_result.json")
    assert record["coefficient"]["k_gross"] == pytest.approx(ev["f_cfd"] * 15.0, rel=1e-12)
    assert record["convention"]["friction_basis"] == "cfd_measured"
    assert record["convention"]["friction_factor"] == pytest.approx(ev["f_cfd"], rel=1e-12)
    assert record["coefficient"]["k_excess"] == pytest.approx(0.0, abs=1e-12)
    # Physical agreement (WP1 gate, separate from K): f_CFD vs smooth Colebrook.
    assert ev["f_cfd"] / ev["f_colebrook"] - 1 == pytest.approx(-0.0336, abs=5e-4)


# ----- schema rejections -------------------------------------------------------------------------

def test_missing_required_group_rejected():
    r = _store_record()
    del r["licensing"]
    assert "licensing" in _problems(r)


def test_gross_definition_rejected():
    r = _store_record()
    r["convention"]["k_definition"] = "gross"
    assert "k_definition" in _problems(r) or "convention" in _problems(r)


def test_static_pressure_convention_rejected():
    r = _store_record()
    r["convention"]["pressure"] = "static"
    assert "convention" in _problems(r)


def test_approved_needs_reviewer_and_evidence():
    r = _store_record()
    r["status"]["reviewed_by"] = None
    assert "status" in _problems(r)


def test_superseded_needs_successor():
    r = _store_record()
    r["status"]["state"] = "superseded"
    assert "superseded_by" in _problems(r)


def test_cfd_source_needs_cfd_block():
    r = _store_record()
    r["provenance"]["source_type"] = "cfd"
    assert "cfd" in _problems(r)


def test_tee_record_valid_and_its_rules():
    lib.validate_record(_tee_record())
    no_ratio = _tee_record()
    del no_ratio["flow"]["flow_ratio"]
    assert "flow_ratio" in _problems(no_ratio)
    wrong_velocity = _tee_record()
    wrong_velocity["convention"]["reference_velocity"] = "section_bulk"
    assert "combined_flow" in _problems(wrong_velocity)
    single_path = _tee_record()
    single_path["coefficient"]["path"] = "single"
    assert "path" in _problems(single_path) or "coefficient" in _problems(single_path)


def test_non_tee_must_use_single_path():
    r = _store_record()
    r["coefficient"]["path"] = "branch"
    assert "single" in _problems(r)


# ----- library rules beyond the schema -----------------------------------------------------------

def test_gross_excess_inconsistency_rejected():
    r = _load(GEN_EXAMPLE)
    r["coefficient"]["k_excess"] += 0.01
    assert "k_gross - f*leq_over_d" in _problems(r)


def test_leq_without_friction_factor_rejected():
    r = _store_record()
    r["convention"]["leq_over_d"] = 1.5
    r["coefficient"]["k_gross"] = None
    assert "needs friction_factor" in _problems(r)


def test_operating_point_outside_validity_rejected():
    r = _store_record()
    r["flow"]["reynolds"] = 5e3
    assert "flow.reynolds outside" in _problems(r)


def test_parameter_without_range_rejected():
    r = _store_record()
    r["fitting"]["parameters"]["angle_deg"] = 90.0
    assert "no range for fitting parameter angle_deg" in _problems(r)


def test_published_table_needs_source_conversion():
    r = _store_record()
    r["provenance"]["source_type"] = "published_table"
    assert "source_conversion" in _problems(r)
    r["source_conversion"] = {"from_definition": "gross", "from_reference_velocity": "upstream bulk",
                              "method": "K_excess = K_gross - f L_eq/D"}
    lib.validate_record(r)


# ----- store separation --------------------------------------------------------------------------

def test_store_admission_by_state():
    approved = _store_record()
    lib.check_store_admission(approved, "approved")
    with pytest.raises(lib.RecordError, match="not allowed in the generated store"):
        lib.check_store_admission(approved, "generated")
    generated = _store_record()
    generated["status"] = {"state": "generated", "reviewed_by": None, "date": None, "evidence": None}
    lib.check_store_admission(generated, "generated")
    with pytest.raises(lib.RecordError, match="not allowed in the approved store"):
        lib.check_store_admission(generated, "approved")


@pytest.mark.parametrize("path,store", [(GEN_EXAMPLE, "generated"), (APP_EXAMPLE, "approved")])
def test_examples_never_admitted_to_a_store(path, store):
    with pytest.raises(lib.RecordError, match="documentation only"):
        lib.check_store_admission(_load(path), store)


@pytest.mark.parametrize("licence", ["restricted", "unknown"])
def test_only_permitted_licensing_in_stores(licence):
    r = _store_record()
    r["licensing"]["redistribution"] = licence
    lib.validate_record(r)  # a valid record, but not committable
    with pytest.raises(lib.RecordError, match="licensing"):
        lib.check_store_admission(r, "approved")


def test_load_store_rejects_duplicates(tmp_path):
    r = _store_record()
    for name in ("a.json", "b.json"):
        (tmp_path / name).write_text(json.dumps(r), encoding="utf-8")
    with pytest.raises(lib.RecordError, match="duplicate"):
        lib.load_store(tmp_path, "approved")


@pytest.mark.parametrize("store", ["generated", "approved"])
def test_repository_stores_load_clean(store):
    lib.load_store(REPO / "library" / store, store)


# ----- K convention: friction counted exactly once -----------------------------------------------

def _mvp():
    re = ph.reynolds(U_MVP, D_MVP, NU)
    return re, ph.colebrook(re)


def test_mvp_operating_point():
    re, f = _mvp()
    assert re == pytest.approx(26876, abs=1)
    assert f == pytest.approx(0.0241, abs=5e-5)


def test_regression_coincident_reference_planes():
    """Zero-length 'fitting' in a straight pipe: K_gross = K_excess = 0."""
    _, f = _mvp()
    q = ph.dynamic_pressure(U_MVP)
    dp = ph.friction_pressure_drop(f, 0.0, D_MVP, U_MVP)
    k_gross = dp / q
    assert k_gross == 0.0
    assert lib.k_excess_from_gross(k_gross, f, 0.0) == 0.0


@pytest.mark.parametrize("length", [0.5, 1.0, 3.0])
def test_regression_finite_straight_segment(length):
    """Segment of length L between its end planes: K_gross = f L/D, K_excess = 0, and the
    network gives the same pressure drop for 'duct' and 'duct + this fitting'."""
    _, f = _mvp()
    q = ph.dynamic_pressure(U_MVP)
    dp_total = ph.friction_pressure_drop(f, length, D_MVP, U_MVP)
    k_gross = dp_total / q
    assert k_gross == pytest.approx(f * length / D_MVP, rel=1e-12)
    k_excess = lib.k_excess_from_gross(k_gross, f, length / D_MVP)
    assert k_excess == pytest.approx(0.0, abs=1e-12)
    assert ph.loss_coefficient(dp_total, dp_total, U_MVP) == pytest.approx(0.0, abs=1e-12)
    # Network solver: friction over the full centreline length plus K_excess, counted once.
    duct_only = ph.friction_pressure_drop(f, length, D_MVP, U_MVP)
    duct_plus_fitting = duct_only + k_excess * q
    assert duct_plus_fitting == pytest.approx(duct_only, rel=1e-12)


def test_elbow_conversion_at_mvp_point():
    """90-degree bend, R/D = 1: L_eq/D = pi/2, so K_excess = K_gross - f pi/2 (about 0.038 here)."""
    _, f = _mvp()
    offset = f * math.pi / 2
    assert offset == pytest.approx(0.0379, abs=2e-4)
    k_gross = 0.25  # arbitrary input to exercise the arithmetic, not a published value
    k_excess = lib.k_excess_from_gross(k_gross, f, math.pi / 2)
    assert k_excess == pytest.approx(k_gross - offset, rel=1e-12)
    assert lib.k_gross_from_excess(k_excess, f, math.pi / 2) == pytest.approx(k_gross, rel=1e-12)


# ----- use outside the validity range is flagged, never extrapolated -----------------------------

def test_check_use_flags_out_of_range():
    r = _tee_record()
    assert lib.check_use(r, 2e4, {"branch_area_ratio": 0.64}, flow_ratio=0.3) == []
    findings = lib.check_use(r, 5e3, {"branch_area_ratio": 0.4}, flow_ratio=None)
    joined = " | ".join(findings)
    assert "Re 5000 outside" in joined and "branch_area_ratio 0.4 outside" in joined
    assert "flow_ratio not given" in joined
    assert "flow_ratio 0.5 outside" in " ".join(lib.check_use(r, 2e4, {"branch_area_ratio": 0.64}, 0.5))


# ----- review 1 of PR #3: reproduced failures and their rules ------------------------------------

def test_b1_scalar_not_applicable_at_other_area_ratio():
    """Reproduced: check_use accepted area ratio 0.25 for the K = 0.1296 record (Borda-Carnot gives
    0.5625 there). The scalar applies only at its own geometry; the formula range does not widen it."""
    r = _load(APP_EXAMPLE)
    assert r["formula"]["valid_for"]["parameters"]["area_ratio"] == {"min": 0.0, "max": 1.0}
    assert lib.check_use(r, 2e4, {"area_ratio": 0.64}) == []
    assert lib.check_use(r, 2e4, {"area_ratio": (0.100 / 0.125) ** 2}) == []
    assert "area_ratio 0.25 outside" in " ".join(lib.check_use(r, 2e4, {"area_ratio": 0.25}))


def test_b1_geometry_range_must_be_a_single_point():
    r = _store_record()
    r["validity"]["parameters"]["area_ratio"] = {"min": 0.0, "max": 1.0}
    assert "must be the single point" in _problems(r)


def test_b1_flow_ratio_range_must_be_a_single_point():
    r = _tee_record()
    r["validity"]["flow_ratio"] = {"min": 0.0, "max": 1.0}
    assert "flow_ratio must be the single point" in _problems(r)


def test_b1_reynolds_range_needs_justification():
    r = _store_record()
    del r["validity"]["reynolds_justification"]
    assert "reynolds_justification" in _problems(r)
    r["validity"]["reynolds"] = {"min": 2e4, "max": 2e4}
    r.pop("formula")
    lib.validate_record(r)


def test_b1_formula_must_contain_the_record():
    r = _store_record()
    r["formula"]["valid_for"]["parameters"]["area_ratio"] = {"min": 0.0, "max": 0.5}
    assert "outside formula.valid_for" in _problems(r)


def _reproduced_bad_expansion():
    r = _store_record()
    r["convention"]["reference_velocity"] = "downstream_bulk"
    r["fitting"]["parameters"] = {}
    r["validity"]["parameters"] = {}
    r.pop("formula")
    r["coefficient"].update(k_excess=float("nan"), k_gross=None)
    return r


def test_b2_reproduced_record_rejected_from_approved_store():
    with pytest.raises(lib.RecordError):
        lib.check_store_admission(_reproduced_bad_expansion(), "approved")


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_b2_non_finite_numbers_rejected(value):
    r = _store_record()
    r["coefficient"]["k_excess"] = value
    r["coefficient"]["k_gross"] = None
    assert "non-finite" in _problems(r)


def test_b2_non_finite_json_tokens_rejected_on_load(tmp_path):
    text = json.dumps(_store_record()).replace('"k_excess": 0.1295999999999999', '"k_excess": NaN')
    assert "NaN" in text
    with pytest.raises(ValueError, match="non-finite"):
        lib.loads_record(text)
    (tmp_path / "r.json").write_text(text, encoding="utf-8")
    with pytest.raises(lib.RecordError, match="non-finite"):
        lib.load_store(tmp_path, "approved")


def test_b2_sudden_expansion_needs_upstream_velocity():
    r = _store_record()
    r["convention"]["reference_velocity"] = "downstream_bulk"
    assert "upstream_bulk" in _problems(r)


def test_b2_sudden_expansion_needs_its_geometry():
    r = _store_record()
    r["fitting"]["parameters"] = {}
    r["validity"]["parameters"] = {}
    r.pop("formula")
    assert "needs parameters ['area_ratio']" in _problems(r)


def test_b2_sudden_contraction_uses_downstream_velocity():
    r = _store_record()
    r["fitting"]["type"] = "sudden_contraction"
    assert "downstream_bulk" in _problems(r)
    r["convention"]["reference_velocity"] = "downstream_bulk"
    lib.validate_record(r)


def test_b2_parameter_domain_enforced():
    r = _store_record()
    r["fitting"]["parameters"]["area_ratio"] = 1.2
    assert "outside its physical domain" in _problems(r)


def _bend(leq):
    r = _store_record()
    r.pop("formula")
    r["fitting"].update(type="bend", parameters={"angle_deg": 90.0, "r_over_d": 1.0})
    r["validity"]["parameters"] = {"angle_deg": {"min": 90.0, "max": 90.0}, "r_over_d": {"min": 1.0, "max": 1.0}}
    r["convention"].update(reference_velocity="section_bulk", leq_over_d=leq, friction_factor=0.0241,
                           friction_basis="colebrook_smooth")
    r["coefficient"].update(k_gross=None, k_excess=0.2)
    return r


def test_b2_bend_equivalent_length_rule():
    lib.validate_record(_bend(math.pi / 2))
    assert "needs leq_over_d" in _problems(_bend(1.0))


def test_b2_straight_segment_equivalent_length_rule():
    r = _load(GEN_EXAMPLE)
    r["convention"]["leq_over_d"] = 10.0
    assert "needs leq_over_d = 15.0" in _problems(r)


def test_b2_cfd_records_use_measured_friction():
    r = _load(GEN_EXAMPLE)
    r["convention"]["friction_basis"] = "colebrook_smooth"
    assert "cfd_measured" in _problems(r)


def test_b2_negative_excess_k_is_legitimate():
    """Physically legitimate negative K_excess (e.g. a tee straight path) must be admitted."""
    r = _tee_record()
    r["coefficient"].update(path="straight", k_excess=-0.05, k_gross=None)
    lib.check_store_admission(r, "approved")


def test_b3_python_ci_runs_on_library_changes():
    text = (REPO / ".github" / "workflows" / "python-tests.yml").read_text(encoding="utf-8")
    path_lines = [line for line in text.splitlines() if line.strip().startswith("paths:")]
    assert len(path_lines) == 2
    assert all('"library/**"' in line for line in path_lines)


def _version(r, version, state, superseded_by=None):
    r = copy.deepcopy(r)
    r["record_version"] = version
    r["status"] = {"state": state, "reviewed_by": "test", "date": "2026-12-19", "evidence": "test"}
    if superseded_by:
        r["status"]["superseded_by"] = superseded_by
    return r


def test_s1_active_approved_excludes_superseded(tmp_path):
    base = _store_record()
    old = _version(base, 1, "superseded", superseded_by=base["id"])
    new = _version(base, 2, "approved")
    for i, r in enumerate((old, new)):
        (tmp_path / f"{i}.json").write_text(json.dumps(r), encoding="utf-8")
    active = lib.load_active_approved(tmp_path)
    assert list(active) == [base["id"]] and active[base["id"]]["record_version"] == 2


def test_s1_two_active_versions_rejected():
    base = _store_record()
    with pytest.raises(lib.RecordError, match="more than one approved version"):
        lib.active_approved([_version(base, 1, "approved"), _version(base, 2, "approved")])


def test_s1_superseded_needs_an_active_successor():
    base = _store_record()
    with pytest.raises(lib.RecordError, match="no active approved record"):
        lib.active_approved([_version(base, 1, "superseded", superseded_by="missing.id")])
