# Fitting library

Local-loss coefficients for the ventilation network solver. Library K is **excess K**: the friction of the fitting's own
centreline length is not in K, because the network solver counts it as duct friction
(`documentation/K-Convention.md`).

| Folder | Content | Who writes |
| --- | --- | --- |
| `generated/` | Coefficients not yet approved: CFD output or values entered from a source (states `generated`, `under_review`, `rejected`) | CFD pipeline, contributors |
| `approved/` | Coefficients the solver and the course may use (states `approved`, `superseded`) | Only an owner-reviewed PR that meets the record's gate |
| `examples/` | Documentation examples (`"example": true`); never loaded as store content | - |

Every record follows `python/samfoam/schema/fitting-record.v1.schema.json` and the rules in `samfoam.library`
(gross/excess consistency, validity ranges, store separation, licensing). Only records with
`licensing.redistribution = permitted` may be committed to a store. Check a store with:

```bash
cd python && python -m pip install -e .[library]
python -c "from samfoam.library import load_active_approved; print(len(load_active_approved('../library/approved')))"
```

Each record is one scalar at one operating point: it applies only at its own geometry and flow ratio, and over a
Reynolds range only if that range is justified; a `formula` block never widens it. Outside that, `samfoam.library.check_use`
returns the findings the caller must show to the user; nothing is extrapolated. The solver uses only active approved
records (`load_active_approved`); superseded records stay for traceability. CFD never runs in the learner workflow; a missing coefficient is flagged and requested.
