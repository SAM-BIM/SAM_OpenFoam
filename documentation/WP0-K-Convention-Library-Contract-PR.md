# WP0 - K convention, fitting library contract, reference criteria - PR record

Phase 4 plan WP0 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, merged `bf704a68`). Base:
`sow/2026-Q4` (`0c2fac6c`). Branch: `claude/wp0-k-convention`. Validated content SHA:
`5c0a1f0d7826b0b186ddd2270d8bf3637c0c373f`. Record-only commits follow; the final PR head and hosted checks are in
the PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status
Ready for review. Documentation, schema, validation code and tests only. **No CFD**: WP1 onward is not started.

## Work
- `documentation/K-Convention.md` (normative): library K is excess K; the network solver counts friction once over
  the full centreline length, fittings included; CFD K_excess = K_gross - f L_eq/D with the same L_eq; published
  sources classified and converted; L_eq and reference velocity per fitting type (tees: combined-flow velocity,
  owner approved); the two regression cases with numbers at the MVP point (D = 0.125 m, U = 3.2595 m/s, Re 26 876,
  f 0.02410; 1 m segment: K_gross 0.1928, K_excess 0); f pi/2 = 0.038 at Re 26 876 and 0.054 at Re 6 700.
- `python/samfoam/schema/fitting-record.v1.schema.json` (JSON Schema draft 2020-12, version 1.0.0, shipped as package
  data): identity, geometry, flow, coefficient (K_excess, K_gross, path), convention (excess and total pressure
  enforced), source conversion, validity ranges, provenance (CFD block required for CFD records), licensing,
  uncertainty (numerical, model, reference separately, `null` with a reason when not assessed), validation status
  (approved needs reviewer, date, evidence; superseded needs a successor). Tee records require flow ratio and the
  combined-flow reference velocity.
- `python/samfoam/library.py`: `validate_record` (schema plus rules JSON Schema cannot express: K_excess = K_gross -
  f L_eq/D to 1e-6, f required when L_eq > 0, operating point inside its validity range, a range for every geometry
  parameter, `source_conversion` required for published tables); `check_store_admission` and `load_store`
  (generated store: generated / under_review / rejected; approved store: approved / superseded; no example records;
  only `redistribution = permitted`; unique id and version); `check_use` (out-of-range findings, never
  extrapolation); `k_excess_from_gross`, `k_gross_from_excess`.
- `library/`: empty `generated/` and `approved/` stores with READMEs; two example records, flagged `example: true`:
  - `examples/generated/example.straight-segment.cfd-pr1.json`: the real PR #1 CFD result as a 15 D segment.
    K_gross = 0.284939, K_excess = -0.009896 (a correct method gives 0); shows why generated is not approved.
  - `examples/approved/example.sudden-expansion.borda-carnot.json`: 100 to 125 mm, K = (1 - 0.64)^2 = 0.1296;
    approval fields marked illustrative.
- `documentation/Reference-Selection-Criteria.md`: criteria C1-C7 (C1-C3 required), process (choice frozen before
  results), candidates to assess for WP3 (Idelchik, ASHRAE, CIBSE Guide C), record template.
- `python/pyproject.toml`: optional extra `library = ["jsonschema>=4.18"]`; `test` extra includes it; schema as package
  data. `README.md`: layout and convention pointer.

## Decisions and assumptions
- jsonschema is an optional dependency used only for library validation; the CFD driver stays standard-library only
  (earlier project decision kept for the driver).
- Schema v1 holds one operating point per record; Re or flow-ratio ranges are sets of records. Tables or functions
  come in a later schema version.
- L_eq for reducers and tees is provisional until their first records (K-Convention section 3).
- Example records live outside the stores and are rejected by the store loader.

## Files changed
`documentation/K-Convention.md`, `documentation/Reference-Selection-Criteria.md`, this record,
`python/samfoam/library.py`, `python/samfoam/schema/fitting-record.v1.schema.json`, `python/tests/test_library.py`,
`python/pyproject.toml`, `README.md`, `library/README.md`, `library/generated/README.md`,
`library/approved/README.md`, `library/examples/generated/example.straight-segment.cfd-pr1.json`,
`library/examples/approved/example.sudden-expansion.borda-carnot.json`.

## Validation (local, Linux, Python 3.13, on `5c0a1f0d`)
- `cd python && python -m pytest -q`: **70 passed** (37 existing, 33 new).
- Clean virtual environment, as CI installs: `python -m venv v && v/bin/pip install -e '.[test]' && v/bin/python -m
  pytest -q`: **70 passed** (jsonschema 4.26.0).
- Mutation checks: disabling the gross/excess consistency rule fails `test_gross_excess_inconsistency_rejected`;
  disabling the store-state rule fails `test_store_admission_by_state`; both restored.
- `pip wheel .`: the wheel contains `samfoam/schema/fitting-record.v1.schema.json`.
- Not run: CFD (out of scope for WP0). Hosted CI: see the PR description.

## Unresolved, risks
- No published reference selected: needs the licensed copies (owner action), recorded in
  `Reference-Selection-Criteria.md` before WP3.
- Sudden-expansion acceptance band (plan section 6) still to be set before WP2 results.
- The network solver is not in this repository; the convention must be adopted where it is implemented.
- Exact v2606 low-Re wall BCs to confirm before WP1.

## Next step
Owner review of this PR. After merge: closeout; then the reference selection (owner) and WP1 (wall-resolved straight
pipe at D = 0.125 m, U = 3.2595 m/s) on a new branch, starting with the v2606 low-Re wall BC check.
