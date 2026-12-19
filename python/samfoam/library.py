# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Fitting library records: validation, store separation and validity checks.

Normative definition: documentation/K-Convention.md. Library K is excess K.

Two stores, kept apart on purpose:
- ``generated``: coefficients produced by CFD or entered from a source, not yet approved
  (states generated, under_review, rejected). CFD writes only here.
- ``approved``: coefficients the network solver and the course may use
  (states approved, superseded). Records move here only through an owner-reviewed PR.

Schema conformance needs the optional ``jsonschema`` package (``pip install -e .[library]``);
the CFD driver itself stays standard-library only.
"""

from __future__ import annotations

import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema") / "fitting-record.v1.schema.json"
SCHEMA_MAJOR = 1

STORE_STATES = {
    "generated": {"generated", "under_review", "rejected"},
    "approved": {"approved", "superseded"},
}

# |K_gross - f L_eq/D - K_excess| allowed in a stored record (values are computed, not measured, here).
CONVERSION_TOL = 1e-6


class RecordError(ValueError):
    """A record breaks the schema or a library rule. ``problems`` lists every finding."""

    def __init__(self, record_id: str, problems: list[str]):
        self.record_id = record_id
        self.problems = problems
        super().__init__(f"{record_id}: " + "; ".join(problems))


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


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
    which the network solver already counts as duct friction."""
    return k_gross - friction_factor * leq_over_d


def k_gross_from_excess(k_excess: float, friction_factor: float, leq_over_d: float) -> float:
    return k_excess + friction_factor * leq_over_d


def _in(rng: dict, value: float) -> bool:
    return rng["min"] <= value <= rng["max"]


def _rule_problems(record: dict) -> list[str]:
    """Library rules beyond JSON Schema. Assumes the record already passed the schema."""
    problems: list[str] = []
    coef, conv = record["coefficient"], record["convention"]
    validity, flow = record["validity"], record["flow"]

    # Friction counted once: stored gross and excess must agree with the stated f and L_eq.
    if conv["leq_over_d"] > 0 and conv["friction_factor"] is None:
        problems.append("convention: leq_over_d > 0 needs friction_factor")
    if coef["k_gross"] is not None:
        f = conv["friction_factor"] if conv["friction_factor"] is not None else 0.0
        expected = k_excess_from_gross(coef["k_gross"], f, conv["leq_over_d"])
        if abs(expected - coef["k_excess"]) > CONVERSION_TOL:
            problems.append(f"coefficient: k_excess {coef['k_excess']!r} != k_gross - f*leq_over_d = {expected!r}")

    # The record's own operating point must sit inside its stated validity range.
    for name, rng in validity["parameters"].items():
        if rng["min"] > rng["max"]:
            problems.append(f"validity: {name} min > max")
    for name in ("reynolds", "flow_ratio"):
        rng = validity.get(name)
        if rng and rng["min"] > rng["max"]:
            problems.append(f"validity: {name} min > max")
    if not _in(validity["reynolds"], flow["reynolds"]):
        problems.append("validity: flow.reynolds outside validity.reynolds")
    if "flow_ratio" in flow and "flow_ratio" in validity and not _in(validity["flow_ratio"], flow["flow_ratio"]):
        problems.append("validity: flow.flow_ratio outside validity.flow_ratio")
    for name, value in record["fitting"]["parameters"].items():
        rng = validity["parameters"].get(name)
        if rng is None:
            problems.append(f"validity: no range for fitting parameter {name}")
        elif not _in(rng, value):
            problems.append(f"validity: fitting parameter {name}={value} outside its range")

    if record["provenance"]["source_type"] == "published_table" and "source_conversion" not in record:
        problems.append("source_conversion: required for published_table records (convention of the source)")
    return problems


def validate_record(record: dict) -> None:
    """Raise RecordError unless the record meets the schema and the library rules."""
    rid = record.get("id", "<no id>") if isinstance(record, dict) else "<not an object>"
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
    """Load and check every ``*.json`` record in a store directory; ids and versions must be unique."""
    records, seen = [], set()
    for path in sorted(Path(directory).glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        check_store_admission(record, store)
        key = (record["id"], record["record_version"])
        if key in seen:
            raise RecordError(record["id"], [f"duplicate id/record_version in {directory}"])
        seen.add(key)
        records.append(record)
    return records


def check_use(record: dict, reynolds: float, parameters: dict[str, float],
              flow_ratio: float | None = None) -> list[str]:
    """Out-of-range findings for using ``record`` at this condition. The caller flags them to the
    user; the coefficient is never silently extrapolated. Empty list = inside the validity range."""
    findings = []
    validity = record["validity"]
    if not _in(validity["reynolds"], reynolds):
        findings.append(f"Re {reynolds:g} outside {validity['reynolds']['min']:g}-{validity['reynolds']['max']:g}")
    for name, rng in validity["parameters"].items():
        if name not in parameters:
            findings.append(f"{name} not given")
        elif not _in(rng, parameters[name]):
            findings.append(f"{name} {parameters[name]:g} outside {rng['min']:g}-{rng['max']:g}")
    if "flow_ratio" in validity:
        if flow_ratio is None:
            findings.append("flow_ratio not given")
        elif not _in(validity["flow_ratio"], flow_ratio):
            findings.append(f"flow_ratio {flow_ratio:g} outside "
                            f"{validity['flow_ratio']['min']:g}-{validity['flow_ratio']['max']:g}")
    return findings
