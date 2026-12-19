# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Fitting library records: validation, store separation, applicability and active selection.

Normative definition: documentation/K-Convention.md. Library K is excess K.

Two stores, kept apart on purpose:
- ``generated``: coefficients produced by CFD or entered from a source, not yet approved
  (states generated, under_review, rejected). CFD writes only here.
- ``approved``: coefficients that passed review (states approved, superseded). Records move here
  only through an owner-reviewed PR. The solver uses only the active ones: ``active_approved``.

A record is one scalar coefficient at one operating point (schema v1). Its ``validity`` is where
that scalar applies: geometry parameters and flow ratio are single points; a Reynolds range needs a
justification. A ``formula`` block may document the formula's own wider range; it never widens
the scalar's applicability.

Schema conformance needs the optional ``jsonschema`` package (``pip install -e .[library]``);
the CFD driver itself stays standard-library only.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema") / "fitting-record.v1.schema.json"
SCHEMA_MAJOR = 1

STORE_STATES = {
    "generated": {"generated", "under_review", "rejected"},
    "approved": {"approved", "superseded"},
}

# |K_gross - f L_eq/D - K_excess| and the L_eq rules, allowed in a stored record (computed values).
CONVERSION_TOL = 1e-6
# Relative tolerance when matching a single-point parameter (floating-point round-off only).
POINT_REL_TOL = 1e-9


def _open(lo=None, hi=None, lo_incl=False, hi_incl=False):
    return (lo, hi, lo_incl, hi_incl)


# Domain of each geometry parameter: (min, max, min inclusive, max inclusive); None = unbounded.
PARAMETER_DOMAINS = {
    "length_over_d": _open(0.0, None),
    "r_over_d": _open(0.0, None),
    "angle_deg": _open(0.0, 180.0, hi_incl=True),
    "area_ratio": _open(0.0, 1.0),          # smaller area / larger area
    "branch_area_ratio": _open(0.0, None),  # branch area / combined-duct area
}


def _leq_straight(p):
    return p["length_over_d"]


def _leq_bend(p):
    return math.radians(p["angle_deg"]) * p["r_over_d"]


def _leq_zero(p):
    return 0.0


# Per fitting type: required geometry parameters, allowed reference velocities, and the
# equivalent length L_eq/D (a function of the parameters) or None where it is still provisional.
FITTING_RULES = {
    "straight_segment": ({"length_over_d"}, {"section_bulk"}, _leq_straight),
    "bend": ({"angle_deg", "r_over_d"}, {"section_bulk"}, _leq_bend),
    "sudden_expansion": ({"area_ratio"}, {"upstream_bulk"}, _leq_zero),
    "sudden_contraction": ({"area_ratio"}, {"downstream_bulk"}, _leq_zero),
    "reducer": ({"area_ratio", "length_over_d"}, {"section_bulk", "upstream_bulk", "downstream_bulk"},
                _leq_straight),  # provisional (K-Convention section 3)
    "tee_dividing": ({"branch_area_ratio"}, {"combined_flow"}, None),   # L_eq provisional
    "tee_combining": ({"branch_area_ratio"}, {"combined_flow"}, None),  # L_eq provisional
    "terminal": (set(), {"section_bulk"}, _leq_zero),
    "other": (set(), {"section_bulk", "upstream_bulk", "downstream_bulk", "combined_flow"}, None),
}


class RecordError(ValueError):
    """A record breaks the schema or a library rule. ``problems`` lists every finding."""

    def __init__(self, record_id: str, problems: list[str]):
        self.record_id = record_id
        self.problems = problems
        super().__init__(f"{record_id}: " + "; ".join(problems))


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _reject_constant(token: str):
    raise ValueError(f"non-finite JSON number {token} is not allowed")


def loads_record(text: str) -> dict:
    """Parse a record; NaN, Infinity and -Infinity tokens are rejected."""
    return json.loads(text, parse_constant=_reject_constant)


def _non_finite(obj, path="") -> list[str]:
    if isinstance(obj, float) and not math.isfinite(obj):
        return [f"non-finite number at {path or '<root>'}"]
    if isinstance(obj, dict):
        return [p for k, v in obj.items() for p in _non_finite(v, f"{path}/{k}")]
    if isinstance(obj, list):
        return [p for i, v in enumerate(obj) for p in _non_finite(v, f"{path}/{i}")]
    return []


def _schema_problems(record: dict) -> list[str]:
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise RuntimeError("schema validation needs jsonschema: pip install -e .[library]") from exc
    validator = Draft202012Validator(load_schema())
    return [f"schema: {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(validator.iter_errors(record), key=lambda e: list(e.absolute_path))]


def k_excess_from_gross(k_gross: float, friction_factor: float, leq_over_d: float) -> float:
    """K_excess = K_gross - f L_eq/D: removes the friction of the fitting's own centreline length,
    which the network solver already counts as duct friction. K_excess may be negative."""
    return k_gross - friction_factor * leq_over_d


def k_gross_from_excess(k_excess: float, friction_factor: float, leq_over_d: float) -> float:
    return k_excess + friction_factor * leq_over_d


def _in(rng: dict, value: float, rel: float = 0.0) -> bool:
    tol = rel * max(abs(rng["min"]), abs(rng["max"]), abs(value))
    return rng["min"] - tol <= value <= rng["max"] + tol


def _is_point(rng: dict, value: float) -> bool:
    tol = POINT_REL_TOL * max(abs(value), 1e-300)
    return abs(rng["min"] - value) <= tol and abs(rng["max"] - value) <= tol


def _in_domain(name: str, value: float) -> bool:
    lo, hi, lo_incl, hi_incl = PARAMETER_DOMAINS[name]
    if lo is not None and (value < lo or (value == lo and not lo_incl)):
        return False
    if hi is not None and (value > hi or (value == hi and not hi_incl)):
        return False
    return True


def _fitting_problems(record: dict) -> list[str]:
    problems: list[str] = []
    fitting, conv = record["fitting"], record["convention"]
    ftype, params = fitting["type"], fitting["parameters"]
    required, velocities, leq_rule = FITTING_RULES[ftype]

    missing = sorted(required - params.keys())
    if missing:
        problems.append(f"fitting: {ftype} needs parameters {missing}")
    for name, value in params.items():
        if name in PARAMETER_DOMAINS and not _in_domain(name, value):
            problems.append(f"fitting: {name}={value} outside its physical domain")
    if conv["reference_velocity"] not in velocities:
        problems.append(f"convention: {ftype} uses reference_velocity {sorted(velocities)}, "
                        f"not {conv['reference_velocity']!r}")
    if leq_rule is not None and not missing:
        expected = leq_rule(params)
        if abs(conv["leq_over_d"] - expected) > CONVERSION_TOL:
            problems.append(f"convention: {ftype} needs leq_over_d = {expected!r}, got {conv['leq_over_d']!r}")
    if ftype == "other" and not record.get("description"):
        problems.append("description: required for fitting type 'other'")
    return problems


def _rule_problems(record: dict) -> list[str]:
    """Library rules beyond JSON Schema. Assumes the record already passed the schema."""
    problems = _fitting_problems(record)
    coef, conv = record["coefficient"], record["convention"]
    validity, flow = record["validity"], record["flow"]

    # Friction counted once: stored gross and excess must agree with the stated f and L_eq.
    if conv["leq_over_d"] > 0 and conv["friction_factor"] is None:
        problems.append("convention: leq_over_d > 0 needs friction_factor")
    if conv["leq_over_d"] > 0 and conv["friction_basis"] == "not_needed":
        problems.append("convention: friction_basis 'not_needed' only when leq_over_d = 0")
    if record["provenance"]["source_type"] == "cfd" and conv["leq_over_d"] > 0 \
            and conv["friction_basis"] != "cfd_measured":
        problems.append("convention: CFD records use friction_basis 'cfd_measured' (K-Convention 2.2)")
    if coef["k_gross"] is not None:
        f = conv["friction_factor"] if conv["friction_factor"] is not None else 0.0
        expected = k_excess_from_gross(coef["k_gross"], f, conv["leq_over_d"])
        if abs(expected - coef["k_excess"]) > CONVERSION_TOL:
            problems.append(f"coefficient: k_excess {coef['k_excess']!r} != k_gross - f*leq_over_d = {expected!r}")

    # Applicability of the scalar: geometry and flow ratio are single points at the record's values.
    for name, rng in validity["parameters"].items():
        if name not in record["fitting"]["parameters"]:
            problems.append(f"validity: range for {name}, which is not a fitting parameter")
    for name, value in record["fitting"]["parameters"].items():
        rng = validity["parameters"].get(name)
        if rng is None:
            problems.append(f"validity: no range for fitting parameter {name}")
        elif not _is_point(rng, value):
            problems.append(f"validity: {name} must be the single point {value!r} for a scalar record "
                            f"(use formula.valid_for for the formula's own range)")
    if "flow_ratio" in flow:
        rng = validity.get("flow_ratio")
        if rng is not None and not _is_point(rng, flow["flow_ratio"]):
            problems.append("validity: flow_ratio must be the single point flow.flow_ratio for a scalar record")
    re_rng = validity["reynolds"]
    if re_rng["min"] > re_rng["max"]:
        problems.append("validity: reynolds min > max")
    elif not _in(re_rng, flow["reynolds"]):
        problems.append("validity: flow.reynolds outside validity.reynolds")
    elif re_rng["min"] != re_rng["max"] and not validity.get("reynolds_justification"):
        problems.append("validity: a Reynolds range needs reynolds_justification "
                        "(why K is independent of Re over it)")

    formula = record.get("formula")
    if formula:
        for name, value in record["fitting"]["parameters"].items():
            frng = formula["valid_for"]["parameters"].get(name)
            if frng is not None and not _in(frng, value):
                problems.append(f"formula: record {name}={value} outside formula.valid_for")
        frng = formula["valid_for"].get("reynolds")
        if frng is not None and not (frng["min"] <= re_rng["min"] and re_rng["max"] <= frng["max"]):
            problems.append("formula: validity.reynolds outside formula.valid_for.reynolds")

    if record["provenance"]["source_type"] == "published_table" and "source_conversion" not in record:
        problems.append("source_conversion: required for published_table records (convention of the source)")
    return problems


def validate_record(record: dict) -> None:
    """Raise RecordError unless the record meets the schema and the library rules."""
    rid = record.get("id", "<no id>") if isinstance(record, dict) else "<not an object>"
    problems = _non_finite(record)
    if not problems:
        problems = _schema_problems(record)
    if not problems:
        problems = _rule_problems(record)
    if problems:
        raise RecordError(rid, problems)


def check_store_admission(record: dict, store: str) -> None:
    """Raise RecordError unless a valid record may live in ``store`` ("generated" or "approved")."""
    if store not in STORE_STATES:
        raise ValueError(f"unknown store {store!r}")
    validate_record(record)
    problems = []
    state = record["status"]["state"]
    if state not in STORE_STATES[store]:
        problems.append(f"status: state {state!r} not allowed in the {store} store")
    if record.get("example"):
        problems.append("example records are documentation only, not store content")
    if record["licensing"]["redistribution"] != "permitted":
        problems.append("licensing: only redistribution=permitted records may be committed to a store")
    if problems:
        raise RecordError(record["id"], problems)


def load_store(directory: Path, store: str) -> list[dict]:
    """Load and check every ``*.json`` record in a store directory; ids and versions must be unique.
    In the approved store, each id has at most one active (approved) version and every superseded
    record names a successor id that is active in the store."""
    records, seen = [], set()
    for path in sorted(Path(directory).glob("*.json")):
        try:
            record = loads_record(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise RecordError(path.name, [str(exc)]) from exc
        check_store_admission(record, store)
        key = (record["id"], record["record_version"])
        if key in seen:
            raise RecordError(record["id"], [f"duplicate id/record_version in {directory}"])
        seen.add(key)
        records.append(record)
    if store == "approved":
        active_approved(records)
    return records


def active_approved(records: list[dict]) -> dict[str, dict]:
    """The records the network solver and course may use: state ``approved`` only (superseded
    excluded), keyed by id. Raises RecordError if an id has more than one approved version or a
    superseded record points to an id with no active version."""
    active: dict[str, dict] = {}
    for r in records:
        if r["status"]["state"] != "approved":
            continue
        if r["id"] in active:
            raise RecordError(r["id"], ["more than one approved version; supersede the older one"])
        active[r["id"]] = r
    for r in records:
        if r["status"]["state"] == "superseded" and r["status"]["superseded_by"] not in active:
            raise RecordError(r["id"], [f"superseded_by {r['status']['superseded_by']!r} has no active approved record"])
    return active


def load_active_approved(directory: Path) -> dict[str, dict]:
    """Load the approved store and return only its active records."""
    return active_approved(load_store(directory, "approved"))


def check_use(record: dict, reynolds: float, parameters: dict[str, float],
              flow_ratio: float | None = None) -> list[str]:
    """Findings for using this scalar coefficient at a condition. The caller flags them to the user;
    the coefficient is never silently extrapolated. Empty list = the condition is inside the record's
    applicability (geometry and flow ratio match its single points, Re inside its range)."""
    findings = []
    validity = record["validity"]
    if not _in(validity["reynolds"], reynolds):
        findings.append(f"Re {reynolds:g} outside {validity['reynolds']['min']:g}-{validity['reynolds']['max']:g}")
    for name, rng in validity["parameters"].items():
        if name not in parameters:
            findings.append(f"{name} not given")
        elif not _in(rng, parameters[name], POINT_REL_TOL):
            findings.append(f"{name} {parameters[name]:g} outside {rng['min']:g}-{rng['max']:g}")
    if "flow_ratio" in validity:
        if flow_ratio is None:
            findings.append("flow_ratio not given")
        elif not _in(validity["flow_ratio"], flow_ratio, POINT_REL_TOL):
            findings.append(f"flow_ratio {flow_ratio:g} outside "
                            f"{validity['flow_ratio']['min']:g}-{validity['flow_ratio']['max']:g}")
    return findings
