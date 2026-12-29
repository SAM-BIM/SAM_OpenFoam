# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Fitting reference datasets: published or measured pressure-loss data kept as evidence.

One dataset (``reference-dataset.v1``) holds the data of one source for one fitting and path:
source, lineage, licence, convention, extraction method, and named variables with rows. It is not
a library coefficient (``samfoam.library``): the solver never reads it. Datasets let sources be
compared on one basis and new sources be added without a schema change.

Two stores:
- ``shared`` (``library/reference-data``): committed. A dataset whose licence does not permit
  redistribution keeps its metadata but must withhold its values (``data_withheld`` true, no rows).
- ``local``: a machine-local folder (``library/reference-data/local`` is git-ignored) that may hold
  the full values of any dataset for the owner's own evaluation. Never commit it.

Schema conformance needs the optional ``jsonschema`` package (``pip install -e .[library]``).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema") / "reference-dataset.v1.schema.json"
TYPE_TAG = "SAM.Analytical.OpenFoam.ReferenceDataset"
STORES = ("shared", "local")


class DatasetError(ValueError):
    """A dataset breaks the schema or a dataset rule. ``problems`` lists every finding."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _reject_constant(token: str):
    raise ValueError(f"non-finite number {token} is not allowed")


def loads_dataset(text: str) -> dict:
    """Parse a dataset; NaN, Infinity and -Infinity tokens are rejected."""
    return json.loads(text, parse_constant=_reject_constant)


def _schema_problems(ds: dict) -> list[str]:
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("schema validation needs jsonschema: pip install -e .[library]") from exc
    validator = Draft202012Validator(load_schema(), format_checker=Draft202012Validator.FORMAT_CHECKER)
    return [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in validator.iter_errors(ds)]


def _rule_problems(ds: dict) -> list[str]:
    problems = []
    names = [v["name"] for v in ds["variables"]]
    if len(set(names)) != len(names):
        problems.append("variables: names must be unique")
    width = len(names)
    rows = 0
    seen = set()
    for i, s in enumerate(ds["series"]):
        if s["name"] in seen:
            problems.append(f"series/{i}: duplicate series name {s['name']!r}")
        seen.add(s["name"])
        for key in s.get("constants", {}):
            if key in names:
                problems.append(f"series/{i}: constant {key!r} is also a variable")
        for j, row in enumerate(s["data"]):
            rows += 1
            if len(row) != width:
                problems.append(f"series/{i}/data/{j}: {len(row)} values, {width} variables")
            if any(v is not None and not math.isfinite(v) for v in row):
                problems.append(f"series/{i}/data/{j}: non-finite value")
    if ds["data_withheld"] and rows:
        problems.append("data_withheld is true but series hold data rows")
    if not ds["data_withheld"] and not rows and ds["extraction"]["status"] != "not_extracted":
        problems.append("no data rows: set data_withheld or extraction.status = not_extracted")
    lin = ds["lineage"]
    if lin["independent"] is True and lin.get("derived_from"):
        problems.append("lineage: independent is true but derived_from is not empty")
    return problems


def validate_dataset(ds: dict) -> None:
    """Raise DatasetError unless the dataset meets the schema and the dataset rules."""
    problems = _schema_problems(ds)
    if not problems:
        problems = _rule_problems(ds)
    if problems:
        raise DatasetError(problems)


def check_store_admission(ds: dict, store: str) -> None:
    """Raise DatasetError unless a valid dataset may live in ``store`` ("shared" or "local")."""
    if store not in STORES:
        raise ValueError(f"unknown store {store!r}")
    validate_dataset(ds)
    if store == "shared" and ds["licensing"]["redistribution"] != "permitted" and not ds["data_withheld"]:
        raise DatasetError([f"{ds['id']}: redistribution is {ds['licensing']['redistribution']!r}; "
                            "the shared store needs data_withheld = true"])


def load_store(directory: Path, store: str = "shared") -> list[dict]:
    """Load and check every ``*.json`` dataset directly in ``directory``; ids must be unique."""
    out, ids = [], set()
    for path in sorted(Path(directory).glob("*.json")):
        ds = loads_dataset(path.read_text(encoding="utf-8"))
        try:
            check_store_admission(ds, store)
        except DatasetError as exc:
            raise DatasetError([f"{path.name}: {p}" for p in exc.problems]) from None
        if ds["id"] in ids:
            raise DatasetError([f"{path.name}: duplicate id {ds['id']!r}"])
        ids.add(ds["id"])
        out.append(ds)
    return out


def merge_local(shared: list[dict], local: list[dict]) -> list[dict]:
    """Shared datasets with withheld values replaced by the local copy of the same id, if any."""
    by_id = {d["id"]: d for d in local}
    return [by_id.get(d["id"], d) if d["data_withheld"] else d for d in shared] + \
           [d for d in local if d["id"] not in {s["id"] for s in shared}]


def to_rows(ds: dict) -> list[dict]:
    """Flatten a dataset to one dict per data row, with source, fitting and series context."""
    names = [v["name"] for v in ds["variables"]]
    base = {
        "dataset_id": ds["id"], "label": ds["label"], "source_kind": ds["source"]["kind"],
        "fitting_type": ds["fitting"]["type"], "shape": ds["fitting"]["shape"], "path": ds["fitting"]["path"],
        "coefficient": ds["convention"]["coefficient"], "reference_velocity": ds["convention"]["reference_velocity"],
        "redistribution": ds["licensing"]["redistribution"], **ds["fitting"].get("parameters", {}),
    }
    rows = []
    for s in ds["series"]:
        for row in s["data"]:
            rows.append({**base, "series": s["name"], **s.get("constants", {}), **dict(zip(names, row))})
    return rows
