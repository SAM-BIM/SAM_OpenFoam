# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Reference duct networks: the Python vectors against the independent hand calculations.

The expected values in tests/data/duct_reference_networks.json ("hand_calculation") are transcribed from
documentation/Duct-Network-Hand-Calculations.md, which was computed without samfoam. Agreement within the rounding of
the transcribed figures is the evidence; the committed vectors file must also regenerate exactly.
"""
import copy
import json
import math
from pathlib import Path

import pytest

from samfoam import duct_reference as dr

DATA = Path(__file__).parent / "data"
DEFINITIONS = json.loads((DATA / "duct_reference_networks.json").read_text(encoding="utf-8"))
VECTORS_FILE = DATA / "duct_reference_vectors.json"
NETWORKS = {n["id"]: n for n in DEFINITIONS["networks"]}

# Hand values are rounded to 5 decimals (Pa, m/s, m), f to 6 decimals, Re to 0.1.
REL = 5e-5
ABS = 5e-5


def _result(network_id):
    return dr.evaluate(NETWORKS[network_id])


def _fitting_key(row):
    return row["node"] if row["kind"] != "tee" else f"{row['node']}:{row['reference'].split(':')[1]}"


@pytest.mark.parametrize("network_id", sorted(NETWORKS))
def test_vectors_match_independent_hand_calculation(network_id):
    hand = NETWORKS[network_id]["hand_calculation"]
    res = _result(network_id)
    assert res["status"] == hand["status"]
    if hand["status"] == "invalid":
        return
    segs = {s["id"]: s for s in res["segments"]}
    for sid, fields in hand.get("segments", {}).items():
        for field, expected in fields.items():
            assert segs[sid][field] == pytest.approx(expected, rel=REL, abs=ABS), (sid, field)
    fits = {_fitting_key(f): f for f in res["fittings"]}
    for key, fields in hand.get("fittings", {}).items():
        for field, expected in fields.items():
            assert fits[key][field] == pytest.approx(expected, rel=REL, abs=ABS), (key, field)
    paths = {p["terminal"]: p for p in res["paths"]}
    for terminal, expected in hand.get("paths", {}).items():
        assert paths[terminal]["total_pa"] == pytest.approx(expected, rel=REL, abs=ABS)
    for terminal, expected in hand.get("known_paths", {}).items():
        assert paths[terminal]["known_pa"] == pytest.approx(expected, rel=REL, abs=ABS)
    for terminal, expected in hand.get("complete_paths", {}).items():
        assert paths[terminal]["complete"] is expected
    if "index_terminal" in hand:
        assert res["index_terminal"] == hand["index_terminal"]
        assert res["required_network_pressure_pa"] == pytest.approx(hand["required_network_pressure_pa"], rel=REL, abs=ABS)
        for terminal, expected in hand["damper_pa"].items():
            assert res["damper_pa"][terminal] == pytest.approx(expected, rel=REL, abs=ABS)
    if "unit_flow_lps" in hand:
        assert res["unit_flow_lps"] == pytest.approx(hand["unit_flow_lps"])


def test_committed_vectors_regenerate_exactly():
    assert json.loads(VECTORS_FILE.read_text(encoding="utf-8")) == json.loads(json.dumps(dr.evaluate_all(DEFINITIONS)))


def test_cli_writes_the_committed_vectors(tmp_path):
    out = tmp_path / "vectors.json"
    assert dr.main([str(DATA / "duct_reference_networks.json"), str(out)]) == 0
    assert out.read_text(encoding="utf-8") == VECTORS_FILE.read_text(encoding="utf-8")


@pytest.mark.parametrize("network_id", [k for k, n in NETWORKS.items() if n["hand_calculation"]["status"] == "incomplete"])
def test_incomplete_never_reports_index_run_or_pressures(network_id):
    res = _result(network_id)
    assert res["index_terminal"] is None
    assert res["required_network_pressure_pa"] is None
    assert res["damper_pa"] is None
    assert res["findings"], "an incomplete result must say what is missing"
    assert any(not p["complete"] and p["total_pa"] is None for p in res["paths"])


@pytest.mark.parametrize("network_id", [k for k, n in NETWORKS.items() if n["hand_calculation"]["status"] == "invalid"])
def test_invalid_produces_no_numbers(network_id):
    res = _result(network_id)
    assert set(res) == {"id", "status", "findings"}
    assert res["findings"]


def test_coefficients_are_sourced_and_synthetic_ones_labelled():
    assert "NOT an engineering coefficient" in DEFINITIONS["test_only_coefficients"]
    for n in DEFINITIONS["networks"]:
        for node in n["nodes"]:
            if node["kind"] in ("bend", "sudden_expansion", "tee", "fitting"):
                source = node.get("coefficient_source", "")
                assert source, (n["id"], node["id"])
                if node["kind"] in ("bend", "sudden_expansion", "tee"):
                    assert source.startswith("synthetic-test-only"), (n["id"], node["id"])


def test_regression_cases_equal_the_plain_run():
    totals = [_result(k)["required_network_pressure_pa"] for k in
              ("A1-straight-run", "A2-coincident-reference-planes", "A3-finite-straight-segment-as-fitting")]
    assert max(totals) - min(totals) < 1e-8
    a3 = _result("A3-finite-straight-segment-as-fitting")
    fitting = next(f for f in a3["fittings"] if f["node"] == "F")
    friction = next(s for s in a3["segments"] if s["id"] == "s1")["friction_factor"]
    assert fitting["k_gross"] == pytest.approx(friction * 1.0 / 0.125, rel=1e-9)
    assert fitting["dp_pa"] == 0.0


def test_zero_length_sudden_expansion_has_a_non_zero_loss():
    res = _result("B1-bend-and-sudden-expansion")
    expansion = next(f for f in res["fittings"] if f["node"] == "X")
    upstream_q = next(s for s in res["segments"] if s["id"] == "s2")["dynamic_pressure_pa"]
    assert expansion["reference"] == "upstream"
    assert expansion["dp_pa"] == pytest.approx(0.1296 * upstream_q, rel=1e-9)
    assert expansion["dp_pa"] > 0.5


def test_bend_centreline_is_trimmed_legs_plus_arc():
    res = _result("B1-bend-and-sudden-expansion")
    lengths = {s["id"]: s["centreline_length_m"] for s in res["segments"]}
    radius = 0.1
    assert lengths["s1"] + lengths["s2"] == pytest.approx(2.0 + 1.5 - 2 * radius + math.pi * radius / 2, abs=1e-9)
    assert lengths["s3"] == pytest.approx(1.0)


@pytest.mark.parametrize("network_id", [k for k, n in NETWORKS.items() if n["hand_calculation"]["status"] == "complete"])
def test_mass_conservation_and_damper_rule(network_id):
    res = _result(network_id)
    terminals = [n for n in NETWORKS[network_id]["nodes"] if n["kind"] == "terminal"]
    assert res["unit_flow_lps"] == pytest.approx(sum(t["flow_lps"] for t in terminals))
    assert res["damper_pa"][res["index_terminal"]] == 0.0
    assert all(v >= 0 for v in res["damper_pa"].values())
    assert res["required_network_pressure_pa"] == max(p["total_pa"] for p in res["paths"])


@pytest.mark.parametrize("network_id", ["B1-bend-and-sudden-expansion", "C1-supply-dividing-tee", "C2-extract-combining-tee"])
def test_drawing_direction_of_segments_does_not_matter(network_id):
    reversed_net = copy.deepcopy(NETWORKS[network_id])
    for s in reversed_net["segments"]:
        s["from"], s["to"] = s["to"], s["from"]
    assert dr.evaluate(reversed_net) == _result(network_id)


def test_supply_and_extract_index_runs_are_independent():
    assert _result("C1-supply-dividing-tee")["index_terminal"] == "S2"  # branch
    assert _result("C2-extract-combining-tee")["index_terminal"] == "E1"  # straight


def test_rule_violations_are_invalid():
    base = NETWORKS["C1-supply-dividing-tee"]
    cases = []
    two_units = copy.deepcopy(base)
    two_units["nodes"][1]["kind"] = "unit"
    cases.append(two_units)
    bad_diameter = copy.deepcopy(base)
    bad_diameter["segments"][0]["diameter_m"] = 0.0
    cases.append(bad_diameter)
    zero_flow = copy.deepcopy(base)
    zero_flow["nodes"][2]["flow_lps"] = 0.0
    cases.append(zero_flow)
    wrong_tee = copy.deepcopy(base)
    wrong_tee["nodes"][1]["straight"] = "s_main"
    cases.append(wrong_tee)
    for case in cases:
        assert dr.evaluate(case)["status"] == "invalid"


def _supply_tee_case():
    network = copy.deepcopy(NETWORKS["C1-supply-dividing-tee"])
    return network, next(node for node in network["nodes"] if node["kind"] == "tee")


@pytest.mark.parametrize("role", ["straight", "branch"])
@pytest.mark.parametrize("fault", ["missing", "null", "duplicate"])
def test_invalid_tee_roles_report_findings_without_numbers(role, fault):
    network, tee = _supply_tee_case()
    if fault == "missing":
        del tee[role]
    elif fault == "null":
        tee[role] = None
    else:
        tee[role] = tee["straight" if role == "branch" else "branch"]
    result = dr.evaluate(network)
    assert result["status"] == "invalid"
    assert set(result) == {"id", "status", "findings"}
    assert any("straight/branch" in finding for finding in result["findings"])


@pytest.mark.parametrize("source", [None, "", "  ", 42])
def test_supplied_coefficients_require_a_nonblank_source(source):
    network, tee = _supply_tee_case()
    if source is None:
        del tee["coefficient_source"]
    else:
        tee["coefficient_source"] = source
    result = dr.evaluate(network)
    assert result["status"] == "invalid"
    assert set(result) == {"id", "status", "findings"}
    assert any("coefficient_source" in finding for finding in result["findings"])


def test_missing_branch_k_preserves_only_the_known_path_total():
    network, tee = _supply_tee_case()
    tee["k_excess"]["branch"] = None
    result = dr.evaluate(network)
    assert result["status"] == "incomplete"
    totals = {p["terminal"]: p["total_pa"] for p in result["paths"]}
    assert totals["S1"] == pytest.approx(5.96707, abs=ABS)
    assert totals["S2"] is None
    for key in ("index_terminal", "required_network_pressure_pa", "damper_pa"):
        assert result[key] is None


def test_absent_coefficients_without_source_remain_incomplete():
    network, tee = _supply_tee_case()
    del tee["coefficient_source"]
    tee["k_excess"] = None
    result = dr.evaluate(network)
    assert result["status"] == "incomplete"
    assert all(p["total_pa"] is None for p in result["paths"])
