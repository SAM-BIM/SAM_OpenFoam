# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Prototype: a drawn duct network (points with x, y, z and ducts between them) to a samfoam.duct_reference network.

The drawing holds only what a person draws: points, ducts with diameters, terminal flows and bend radii. Lengths and
bend angles are taken from the coordinates. Coefficients are kept apart from the geometry, in named sets, so that one
drawing can be calculated with different coefficients. The hand calculation itself stays in samfoam.duct_reference.

  drawn_network.py <drawing.json> [<coefficient set>]      print the calculation

Standard library only. Prototype format, not a proposed SAM format.
"""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from samfoam.duct_reference import evaluate                                    # noqa: E402

SCHEMA = "samfoam.drawn_network.prototype.v0"
DRAWINGS = Path(__file__).resolve().parent / "drawings"
STRAIGHT_TOL_DEG = 0.01


class DrawingError(ValueError):
    """The drawing does not describe a network that can be calculated."""


def load(path):
    path = Path(path)
    if not path.suffix:
        path = DRAWINGS / f"{path}.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("schema") != SCHEMA:
        raise DrawingError(f"{path.name}: schema must be {SCHEMA}")
    return d


def turn_deg(a, b, c):
    """Angle in degrees by which the direction changes at b on the way a -> b -> c (0 = straight on)."""
    u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(b, c)]
    cross = (u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0])
    return math.degrees(math.atan2(math.hypot(*cross), sum(p * q for p, q in zip(u, v))))


def to_network(drawing, coefficients="published"):
    """The samfoam.duct_reference definition of a drawing, with one of its coefficient sets."""
    sets = drawing.get("coefficients", {})
    if sets and coefficients not in sets:
        raise DrawingError(f"unknown coefficient set {coefficients!r}; the drawing has {sorted(sets)}")
    points = {p["id"]: p for p in drawing["points"]}
    if len(points) != len(drawing["points"]):
        raise DrawingError("duplicate point id")
    ends = {k: [] for k in points}
    segments = []
    for d in drawing["ducts"]:
        for e in ("from", "to"):
            if d[e] not in points:
                raise DrawingError(f"duct {d['id']}: unknown point {d[e]}")
        a, b = points[d["from"]], points[d["to"]]
        length = math.dist(a["xyz"], b["xyz"])
        if not length > 0:
            raise DrawingError(f"duct {d['id']}: its two ends are at the same place")
        ends[d["from"]].append(b); ends[d["to"]].append(a)
        segments.append({"id": d["id"], "from": d["from"], "to": d["to"], "diameter_m": d["diameter_m"],
                         "drawn_length_m": round(length, 9)})
    nodes = []
    for k, p in points.items():
        n = {key: v for key, v in p.items() if key != "xyz"}
        if p["kind"] in ("bend", "straight", "sudden_expansion"):
            if len(ends[k]) != 2:
                raise DrawingError(f"point {k} ({p['kind']}): needs exactly two ducts, has {len(ends[k])}")
            turn = turn_deg(ends[k][0]["xyz"], p["xyz"], ends[k][1]["xyz"])
            if p["kind"] == "bend":
                if turn < STRAIGHT_TOL_DEG or turn > 180 - STRAIGHT_TOL_DEG:
                    raise DrawingError(f"point {k}: drawn as a bend but the ducts turn by {turn:.2f} degrees")
                n["angle_deg"] = round(turn, 6)
            elif turn > STRAIGHT_TOL_DEG:
                raise DrawingError(f"point {k} ({p['kind']}): the ducts turn by {turn:.2f} degrees; draw a bend")
        n.update(sets.get(coefficients, {}).get(k, {}))
        nodes.append(n)
    return {"id": drawing["id"], "direction": drawing["direction"], "fluid": drawing["fluid"],
            "roughness_m": drawing["roughness_m"], "nodes": nodes, "segments": segments}


def calculate(drawing, coefficients="published"):
    """Hand-calculation method applied to the drawing (samfoam.duct_reference.evaluate)."""
    return evaluate(to_network(drawing, coefficients))


if __name__ == "__main__":
    print(json.dumps(calculate(load(sys.argv[1]), *sys.argv[2:3]), indent=1))
