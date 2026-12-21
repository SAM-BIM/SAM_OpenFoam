# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Drawn network prototype: coordinates must reproduce the independent hand calculations."""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototypes"))
import drawn_network as dn  # noqa: E402

HAND = {n["id"]: n for n in json.loads(
    (Path(__file__).parent / "data" / "duct_reference_networks.json").read_text(encoding="utf-8"))["networks"]}
CASES = {"A1": "A1-straight-run", "B1": "B1-bend-and-sudden-expansion", "B2": "B2-overlapping-fittings"}


@pytest.mark.parametrize("name", CASES)
def test_drawing_gives_the_same_network_as_the_hand_calculation(name):
    network, hand = dn.to_network(dn.load(name)), HAND[CASES[name]]
    assert network["segments"] == hand["segments"]
    for mine, theirs in zip(network["nodes"], hand["nodes"], strict=True):
        drop = "coefficient_source"
        assert {k: v for k, v in mine.items() if k != drop} == {k: v for k, v in theirs.items() if k != drop}


@pytest.mark.parametrize("name, total", [("A1", 7.39905), ("B1", 5.29967)])
def test_total_matches_the_hand_calculation(name, total):
    result = dn.calculate(dn.load(name))
    assert result["status"] == "complete"
    assert result["required_network_pressure_pa"] == pytest.approx(total, abs=1e-5)


def test_reference_coefficients_change_only_the_fitting_losses():
    drawing = dn.load("B1")
    published, reference = dn.calculate(drawing), dn.calculate(drawing, "reference")
    assert published["segments"] == reference["segments"]
    extra = (0.3536 - 0.20) * published["fittings"][0]["reference_dynamic_pressure_pa"]
    assert (reference["required_network_pressure_pa"] - published["required_network_pressure_pa"]
            == pytest.approx(extra, abs=1e-8))


def test_leg_too_short_for_its_bend_is_refused():
    result = dn.calculate(dn.load("B2"))
    assert result["status"] == "invalid"
    assert "overlap" in result["findings"][0]


def test_position_and_orientation_do_not_matter():
    drawing = dn.load("B1")
    moved = copy.deepcopy(drawing)
    for p in moved["points"]:
        x, y, z = p["xyz"]
        p["xyz"] = [z + 5.0, x - 3.0, y + 1.0]
    assert dn.calculate(moved) == dn.calculate(drawing)


def test_bend_angle_comes_from_the_coordinates():
    drawing = dn.load("B1-bend-alone")
    drawing["points"][2]["xyz"] = [4.0, 2.0, 0.0]
    assert dn.to_network(drawing, "reference")["nodes"][1]["angle_deg"] == pytest.approx(45.0)


@pytest.mark.parametrize("change, message", [
    (lambda d: d["points"][1].update(xyz=[2, 0.5, 0]) or d["points"][1].update(kind="straight"), "draw a bend"),
    (lambda d: d["points"][2].update(xyz=[4, 0, 0]) or d["points"][3].update(xyz=[5, 0, 0]), "drawn as a bend"),
    (lambda d: d["points"][1].update(xyz=[0, 0, 0]), "same place"),
    (lambda d: d["ducts"][0].update(to="missing"), "unknown point"),
    (lambda d: d["points"].append(dict(d["points"][0])), "duplicate"),
])
def test_bad_drawings_are_refused(change, message):
    drawing = dn.load("B1")
    change(drawing)
    with pytest.raises(dn.DrawingError, match=message):
        dn.to_network(drawing)


def test_unknown_coefficient_set_is_refused():
    with pytest.raises(dn.DrawingError, match="unknown coefficient set"):
        dn.calculate(dn.load("B1"), "typo")
