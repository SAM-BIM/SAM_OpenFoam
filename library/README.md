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
python -c "from samfoam.library import load_store; print(len(load_store('../library/approved', 'approved')))"
```

A coefficient is never extrapolated outside its validity range: `samfoam.library.check_use` returns the findings the
caller must show to the user. CFD never runs in the learner workflow; a missing coefficient is flagged and requested.
