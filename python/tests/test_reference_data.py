# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Reference datasets: schema, dataset rules, licensing in the shared store, flattening."""
import copy
import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

from samfoam import reference_data as rd

REPO = Path(__file__).resolve().parents[2]
SHARED = REPO / "library" / "reference-data"
TUE = SHARED / "tue2022.elbow90.r1d.d200.json"


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _problems(ds, store="shared"):
    with pytest.raises(rd.DatasetError) as exc:
        rd.check_store_admission(ds, store)
    return " | ".join(exc.value.problems)


def test_shared_store_loads_and_ids_are_unique():
    datasets = rd.load_store(SHARED, "shared")
    assert len(datasets) >= 1
    assert all(d["_type"] == rd.TYPE_TAG for d in datasets)


def test_shared_store_withholds_every_non_permitted_dataset():
    for d in rd.load_store(SHARED, "shared"):
        if d["licensing"]["redistribution"] != "permitted":
            assert d["data_withheld"] and all(not s["data"] for s in d["series"]), d["id"]


def test_restricted_values_are_refused_by_shared_store_but_allowed_locally():
    ds = _load(TUE)
    ds["licensing"]["redistribution"] = "restricted"
    assert "data_withheld" in _problems(ds, "shared")
    rd.check_store_admission(ds, "local")


def test_row_width_must_match_variables():
    ds = _load(TUE)
    ds["series"][0]["data"][0] = ds["series"][0]["data"][0][:-1]
    assert "values" in _problems(ds)


def test_withheld_dataset_must_not_carry_rows():
    ds = _load(TUE)
    ds["data_withheld"] = True
    assert "data_withheld is true" in _problems(ds)


def test_constant_may_not_shadow_a_variable():
    ds = _load(TUE)
    ds["series"][0]["constants"] = {"Re": 1.0}
    assert "also a variable" in _problems(ds)


def test_independent_dataset_cannot_list_a_parent():
    ds = _load(TUE)
    ds["lineage"]["derived_from"] = ["x"]
    assert "independent" in _problems(ds)


def test_schema_rejects_unknown_field_and_wrong_type_tag():
    ds = _load(TUE)
    ds["extra"] = 1
    ds["_type"] = "SAM.Core.Other"
    msg = _problems(ds)
    assert "extra" in msg and "_type" in msg


def test_non_finite_tokens_rejected():
    with pytest.raises(ValueError):
        rd.loads_dataset('{"a": NaN}')


def test_to_rows_flattens_with_context():
    ds = _load(TUE)
    rows = rd.to_rows(ds)
    assert len(rows) == sum(len(s["data"]) for s in ds["series"])
    first = rows[0]
    assert first["label"] == "TUE" and first["r_over_d"] == 1.0 and "zeta_raw" in first


def test_merge_local_replaces_withheld_values():
    shared = copy.deepcopy(_load(TUE))
    local = copy.deepcopy(shared)
    shared["data_withheld"] = True
    for s in shared["series"]:
        s["data"] = []
    merged = rd.merge_local([shared], [local])
    assert merged[0]["series"][0]["data"] == local["series"][0]["data"]


def test_tue_derived_zeta_is_consistent_with_its_inputs():
    """zeta_raw = dp / (rho v^2 / 2) with the dataset's own rho (internal consistency only)."""
    ds = _load(TUE)
    rho = ds["fluid"]["rho_kg_m3"]
    names = [v["name"] for v in ds["variables"]]
    iv, idp, iz = names.index("v_m_s"), names.index("dp_Pa"), names.index("zeta_raw")
    for row in ds["series"][0]["data"]:
        assert row[iz] == pytest.approx(row[idp] / (0.5 * rho * row[iv] ** 2), abs=1e-4)
