# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Reference evaluator for small tree duct networks: produces verification vectors for the future network solver.

This is verification tooling, not the product solver (that is planned in SAM_Systems, C#; see
documentation/Phase0-SAM_UI-Ductwork-Architecture.md). It exists so that a solver written later, in another
language, can be checked against reproducible numbers, and so that those numbers are themselves checked against
the independent hand calculations in documentation/Duct-Network-Hand-Calculations.md.

Conventions (documentation/K-Convention.md): library K is excess K; friction is counted once, over the full
centreline length, fittings included. Total pressure. SI throughout; flows are given and reported in l/s.

Network definition (JSON-compatible dict):
- ``direction``: ``supply`` (air flows unit -> terminals) or ``extract`` (terminals -> unit).
- ``fluid``: ``rho`` [kg/m3], ``nu`` [m2/s]; ``roughness_m`` (absolute, 0 = smooth).
- ``nodes``: ``id``, ``kind`` and kind-specific data:
  ``unit`` (one); ``terminal`` (``flow_lps``, may be null = duty not established); ``straight`` (coincident reference
  planes, no loss); ``bend`` (``angle_deg``, ``r_over_d``, ``k_excess``); ``sudden_expansion`` (``k_excess``, on the
  upstream velocity, zero length); ``tee`` (``straight``/``branch``: ids of the two segments away from the unit,
  ``k_excess``: {"straight": .., "branch": ..} on the combined-flow velocity); ``fitting`` (generic in-line fitting,
  ``k_excess``, optional ``leq_m`` for the K_gross traceability value). A ``k_excess`` of null is a missing
  coefficient. ``coefficient_source`` must be a nonblank string for every supplied fitting K.
- ``segments``: ``id``, ``from``, ``to`` (node ids, either order), ``diameter_m``, ``drawn_length_m`` (node to node
  between drawn vertices; bends are trimmed from it, see below).

Bend geometry: at a bend of angle theta and centreline radius R = (R/D) D the two adjacent legs are each trimmed by
R tan(theta/2) and the arc R theta is added, half to each leg. If the trims on a segment exceed its drawn length the
fittings overlap and the network is invalid.

Result status:
- ``invalid``: the network breaks a model rule; no numbers are produced.
- ``incomplete``: valid, but a coefficient or a terminal duty is missing; known contributions and totals for
  fully known paths are reported. Incomplete paths have no total. The network has no index run, required network
  pressure or damper pressure, because the missing values could change them.
- ``complete``: everything is known.

The required network pressure is the total-pressure loss of the index run between the unit spigot and the terminal.
It excludes the unit's internal losses and its outdoor-air and exhaust connections.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from samfoam import physics as ph

ROUND_DIGITS = 9
NODE_KINDS = {"unit", "terminal", "straight", "bend", "sudden_expansion", "tee", "fitting"}


def _r(value: float | None) -> float | None:
    return None if value is None else round(value, ROUND_DIGITS)


def _invalid(network_id: str, findings: list[str]) -> dict[str, Any]:
    return {"id": network_id, "status": "invalid", "findings": sorted(findings)}


def evaluate(network: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one network definition and return its result vector."""
    nid = network.get("id", "?")
    findings: list[str] = []

    direction = network.get("direction")
    if direction not in ("supply", "extract"):
        return _invalid(nid, [f"direction must be supply or extract, not {direction!r}"])
    rho = network["fluid"]["rho"]
    nu = network["fluid"]["nu"]
    roughness = network.get("roughness_m", 0.0)

    nodes = {n["id"]: n for n in network["nodes"]}
    if len(nodes) != len(network["nodes"]):
        findings.append("duplicate node id")
    segments = {s["id"]: s for s in network["segments"]}
    if len(segments) != len(network["segments"]):
        findings.append("duplicate segment id")

    adjacency: dict[str, list[str]] = {k: [] for k in nodes}
    for s in segments.values():
        for end in ("from", "to"):
            if s[end] not in nodes:
                findings.append(f"segment {s['id']}: unknown node {s[end]}")
        if s["from"] == s["to"]:
            findings.append(f"segment {s['id']}: starts and ends at the same node")
        if not s["diameter_m"] > 0:
            findings.append(f"segment {s['id']}: diameter must be positive")
        if not s["drawn_length_m"] >= 0:
            findings.append(f"segment {s['id']}: drawn length must not be negative")
        if s["from"] in nodes and s["to"] in nodes:
            adjacency[s["from"]].append(s["id"])
            adjacency[s["to"]].append(s["id"])
    for n in nodes.values():
        if n["kind"] not in NODE_KINDS:
            findings.append(f"node {n['id']}: unknown kind {n['kind']}")
    if findings:
        return _invalid(nid, findings)

    units = [k for k, n in nodes.items() if n["kind"] == "unit"]
    if len(units) != 1:
        return _invalid(nid, [f"exactly one unit node required, found {len(units)}"])
    unit = units[0]

    # Tree check and orientation: parent segment of every node, walking away from the unit.
    if len(segments) != len(nodes) - 1:
        findings.append("not a tree: segments must equal nodes - 1 (loop or disconnected part)")
    parent_seg: dict[str, str | None] = {unit: None}
    order = [unit]
    stack = [unit]
    while stack:
        node = stack.pop()
        for sid in adjacency[node]:
            s = segments[sid]
            other = s["to"] if s["from"] == node else s["from"]
            if sid == parent_seg[node]:
                continue
            if other in parent_seg:
                findings.append("not a tree: loop detected")
                continue
            parent_seg[other] = sid
            order.append(other)
            stack.append(other)
    if len(parent_seg) != len(nodes):
        findings.append("not a tree: some nodes are not connected to the unit")
    if findings:
        return _invalid(nid, sorted(set(findings)))

    def far_end(sid: str, near: str) -> str:
        s = segments[sid]
        return s["to"] if s["from"] == near else s["from"]

    children: dict[str, list[str]] = {k: [] for k in nodes}  # child segments (away from the unit)
    for node in order:
        for sid in adjacency[node]:
            if sid != parent_seg[node]:
                children[node].append(sid)

    # Degree rules per kind.
    expected_children = {"unit": 1, "terminal": 0, "straight": 1, "bend": 1, "sudden_expansion": 1, "fitting": 1, "tee": 2}
    for k, n in nodes.items():
        if len(children[k]) != expected_children[n["kind"]]:
            findings.append(f"node {k} ({n['kind']}): {len(adjacency[k])} connections not allowed")
    if findings:
        return _invalid(nid, findings)

    # Terminal duties and segment flows (sum of downstream terminals; None if any is unknown).
    flow: dict[str, float | None] = {}  # segment id -> m3/s
    for node in reversed(order):
        n = nodes[node]
        if n["kind"] == "terminal":
            q = n.get("flow_lps")
            if q is not None and not q > 0:
                return _invalid(nid, [f"terminal {node}: design flow must be positive or null"])
            node_flow = None if q is None else q / 1000.0
            if q is None:
                findings.append(f"terminal {node}: design flow not established")
        else:
            values = [flow[c] for c in children[node]]
            node_flow = None if any(v is None for v in values) else math.fsum(values)
        if parent_seg[node] is not None:
            flow[parent_seg[node]] = node_flow
    unit_flow = flow[children[unit][0]]

    # Geometry per fitting node.
    for k, n in nodes.items():
        if n["kind"] in ("bend", "straight", "fitting"):
            d_in = segments[parent_seg[k]]["diameter_m"]
            d_out = segments[children[k][0]]["diameter_m"]
            if d_in != d_out:
                findings.append(f"node {k} ({n['kind']}): diameter changes; use a reducer or expansion")
        if n["kind"] == "sudden_expansion":
            d_unit_side = segments[parent_seg[k]]["diameter_m"]
            d_far_side = segments[children[k][0]]["diameter_m"]
            d_up, d_down = (d_unit_side, d_far_side) if direction == "supply" else (d_far_side, d_unit_side)
            if not d_down > d_up:
                findings.append(f"node {k}: not an expansion in the flow direction")
        if n["kind"] == "tee":
            straight, branch = n.get("straight"), n.get("branch")
            if straight == branch or straight not in children[k] or branch not in children[k]:
                findings.append(f"node {k}: straight/branch must name its two segments away from the unit")
    if any("not established" not in f for f in findings):
        return _invalid(nid, [f for f in findings if "not established" not in f])

    # Centreline length per segment: drawn length minus bend trims plus half of each adjacent arc.
    trim = {sid: 0.0 for sid in segments}
    arc_half = {sid: 0.0 for sid in segments}
    for k, n in nodes.items():
        if n["kind"] == "bend":
            sid_list = [parent_seg[k], children[k][0]]
            d = segments[sid_list[0]]["diameter_m"]
            radius = n["r_over_d"] * d
            theta = math.radians(n["angle_deg"])
            if not (0 < theta < math.pi) or not radius > 0:
                return _invalid(nid, [f"node {k}: bend angle must be in (0, 180) degrees and radius positive"])
            for sid in sid_list:
                trim[sid] += radius * math.tan(theta / 2)
                arc_half[sid] += radius * theta / 2
    overlap = [sid for sid in segments if trim[sid] > segments[sid]["drawn_length_m"] + 1e-12]
    if overlap:
        return _invalid(nid, [f"segment {sid}: fittings overlap (trims {trim[sid]:.4f} m > drawn "
                              f"{segments[sid]['drawn_length_m']:.4f} m)" for sid in sorted(overlap)])

    # Segment hydraulics.
    seg_out: dict[str, dict[str, Any]] = {}
    for sid, s in segments.items():
        d = s["diameter_m"]
        length = s["drawn_length_m"] - trim[sid] + arc_half[sid]
        q = flow[sid]
        row: dict[str, Any] = {"id": sid, "diameter_m": d, "drawn_length_m": s["drawn_length_m"],
                               "centreline_length_m": _r(length), "flow_lps": None if q is None else _r(q * 1000)}
        if q is None:
            row.update(velocity_m_s=None, reynolds=None, friction_factor=None, dynamic_pressure_pa=None,
                       gradient_pa_per_m=None, dp_pa=None)
        else:
            v = q / (math.pi * d * d / 4)
            re = ph.reynolds(v, d, nu)
            f = ph.colebrook(re, roughness / d)
            qd = ph.dynamic_pressure(v, rho)
            row.update(velocity_m_s=_r(v), reynolds=_r(re), friction_factor=_r(f), dynamic_pressure_pa=_r(qd),
                       gradient_pa_per_m=_r(f / d * qd), dp_pa=_r(ph.friction_pressure_drop(f, length, d, v, rho)))
        seg_out[sid] = row

    def seg_q(sid: str) -> float | None:
        return seg_out[sid]["dynamic_pressure_pa"]

    # Fitting contributions, keyed (node, path segment); a tee has one per path.
    fit_out: list[dict[str, Any]] = []
    fit_dp: dict[tuple[str, str], float | None] = {}
    for k in order:
        n = nodes[k]
        kind = n["kind"]
        if kind in ("unit", "terminal"):
            continue
        entries: list[tuple[str, float | None, float | None, str]] = []
        if kind == "straight":
            entries.append((children[k][0], 0.0, seg_q(children[k][0]), "section"))
        elif kind in ("bend", "fitting"):
            entries.append((children[k][0], n.get("k_excess"), seg_q(children[k][0]), "section"))
        elif kind == "sudden_expansion":
            up = parent_seg[k] if direction == "supply" else children[k][0]
            entries.append((children[k][0], n.get("k_excess"), seg_q(up), "upstream"))
        elif kind == "tee":
            combined = parent_seg[k]
            for path in ("straight", "branch"):
                entries.append((n[path], (n.get("k_excess") or {}).get(path), seg_q(combined), f"combined_flow:{path}"))
        if kind != "straight" and any(entry[1] is not None for entry in entries):
            source = n.get("coefficient_source")
            if not isinstance(source, str) or not source.strip():
                return _invalid(nid, [f"node {k}: provide a nonblank coefficient_source for supplied K values"])
        for path_seg, k_excess, q_ref, ref in entries:
            if k_excess is None and kind != "straight":
                findings.append(f"node {k}: missing coefficient ({ref})")
            dp = None if (k_excess is None or q_ref is None) else k_excess * q_ref
            row = {"node": k, "kind": kind, "path_segment": path_seg, "reference": ref,
                   "k_excess": k_excess, "reference_dynamic_pressure_pa": q_ref, "dp_pa": _r(dp),
                   "coefficient_source": n.get("coefficient_source", "none" if kind == "straight" else None)}
            if kind == "fitting" and n.get("leq_m") is not None and k_excess is not None:
                f_sec = seg_out[path_seg]["friction_factor"]
                d_sec = segments[path_seg]["diameter_m"]
                row["leq_m"] = n["leq_m"]
                row["k_gross"] = None if f_sec is None else _r(k_excess + f_sec * n["leq_m"] / d_sec)
            if kind == "bend":
                row["centreline_radius_m"] = _r(n["r_over_d"] * segments[path_seg]["diameter_m"])
                row["tangent_trim_m"] = _r(n["r_over_d"] * segments[path_seg]["diameter_m"]
                                           * math.tan(math.radians(n["angle_deg"]) / 2))
            fit_out.append(row)
            fit_dp[(k, path_seg)] = dp

    # Paths from the unit to every terminal.
    paths: list[dict[str, Any]] = []
    for t in sorted(k for k, n in nodes.items() if n["kind"] == "terminal"):
        chain: list[tuple[str, str]] = []  # (node, segment leaving it towards the terminal)
        node = t
        while parent_seg[node] is not None:
            sid = parent_seg[node]
            up = far_end(sid, node)
            chain.append((up, sid))
            node = up
        chain.reverse()
        elements: list[dict[str, Any]] = []
        for up, sid in chain:
            if (up, sid) in fit_dp:
                elements.append({"type": "fitting", "node": up, "dp_pa": _r(fit_dp[(up, sid)])})
            elements.append({"type": "friction", "segment": sid, "dp_pa": seg_out[sid]["dp_pa"]})
        known = [e["dp_pa"] for e in elements if e["dp_pa"] is not None]
        complete = len(known) == len(elements)
        paths.append({"terminal": t, "elements": elements, "known_pa": _r(math.fsum(known)),
                      "total_pa": _r(math.fsum(known)) if complete else None, "complete": complete})

    status = "complete" if all(p["complete"] for p in paths) and not findings else "incomplete"
    result: dict[str, Any] = {"id": nid, "status": status, "direction": direction, "findings": sorted(set(findings)),
                              "unit_flow_lps": None if unit_flow is None else _r(unit_flow * 1000),
                              "segments": [seg_out[s] for s in sorted(seg_out)], "fittings": fit_out, "paths": paths,
                              "index_terminal": None, "required_network_pressure_pa": None, "damper_pa": None}
    if status == "complete":
        index = max(paths, key=lambda p: p["total_pa"])
        result["index_terminal"] = index["terminal"]
        result["required_network_pressure_pa"] = index["total_pa"]
        result["damper_pa"] = {p["terminal"]: _r(index["total_pa"] - p["total_pa"]) for p in paths}
    return result


def evaluate_all(definitions: dict[str, Any]) -> dict[str, Any]:
    """Evaluate every network in a definitions document."""
    return {"schema": "samfoam.duct_reference.vectors.v1",
            "networks": [evaluate(n) for n in definitions["networks"]]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write duct network reference vectors.")
    parser.add_argument("definitions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    definitions = json.loads(args.definitions.read_text(encoding="utf-8"))
    vectors = evaluate_all(definitions)
    args.output.write_text(json.dumps(vectors, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
