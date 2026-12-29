# WP0 - K convention, fitting library contract, reference criteria - PR record

Phase 4 plan WP0 (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, merged `bf704a68`). Base:
`sow/2026-Q4` (`0c2fac6c`). Branch: `claude/wp0-k-convention`. PR: #3. Validated content SHA (revision 2, after
review 1): `a5324b32931286d9fcdeed2178a6b2db8f1d49a3`; revision 1 was `5c0a1f0d`. Record-only commits follow; the final PR head and hosted checks are in
the PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status
Revision 2 ready for final review: all findings of review 1 addressed (section "Review log"). Documentation, schema,
validation code, CI path filter and tests only. **No CFD**: WP1 onward is not started.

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
    K_gross = 0.284939; with the measured f, K_excess = 0 (revision 1 used Colebrook f and showed -0.009896,
    which is the physical disagreement, not an extraction error).
  - `examples/approved/example.sudden-expansion.borda-carnot.json`: 100 to 125 mm, K = (1 - 0.64)^2 = 0.1296;
    approval fields marked illustrative.
- `documentation/Reference-Selection-Criteria.md`: criteria C1-C7 (C1-C3 required), process (choice frozen before
  results), candidates to assess for WP3 (Idelchik, ASHRAE, CIBSE Guide C), record template.
- `python/pyproject.toml`: optional extra `library = ["jsonschema>=4.18"]`; `test` extra includes it; schema as package
  data. `README.md`: layout and convention pointer.

## Revision 2 changes (review 1)
- Scalar applicability (B1): `validity` geometry and flow ratio must be single points at the record's values; a
  Reynolds range needs `reynolds_justification`; new optional `formula` block (expression and its own range) is
  informational and never widens applicability; `check_use` matches single points with a 1e-9 relative tolerance.
- Fitting rules (B2): `FITTING_RULES` per type (required parameters, reference velocity, L_eq: straight L/D, bend
  theta R/D, expansion/contraction/terminal 0, reducer provisional `length_over_d`, tees provisional and not
  enforced); `PARAMETER_DOMAINS`; non-finite numbers rejected in records and as JSON tokens (`loads_record`);
  negative K_excess admitted.
- CI (B3): `library/**` in both `python-tests.yml` path filters.
- Active selection (S1): `active_approved`, `load_active_approved`; one approved version per id; superseded
  records must name an active successor.
- C7 split (S2): C7a validation-use permission required; C7b redistribution recorded.
- CFD friction basis (S3): new `friction_basis` enum; CFD records with L_eq > 0 must use `cfd_measured`; the
  K-Convention separates extraction verification (measured f, K_excess = 0) from physical agreement with Colebrook.
  This refines the merged plan's "f(Re) smooth Colebrook" for CFD records.
- Examples regenerated: CFD segment now uses measured f (K_excess = 0; the -3.4 % against Colebrook is stated as a
  separate check); Borda-Carnot record applies at area ratio 0.64 only, with the formula range 0-1 in `formula`.

## Decisions and assumptions
- jsonschema is an optional dependency used only for library validation; the CFD driver stays standard-library only
  (earlier project decision kept for the driver).
- Schema v1 holds one operating point per record; Re or flow-ratio ranges are sets of records. Tables or functions
  come in a later schema version.
- L_eq for reducers and tees is provisional until their first records (K-Convention section 3).
- Example records live outside the stores and are rejected by the store loader.

## Files changed
`.github/workflows/python-tests.yml` (revision 2), `documentation/K-Convention.md`, `documentation/Reference-Selection-Criteria.md`, this record,
`python/samfoam/library.py`, `python/samfoam/schema/fitting-record.v1.schema.json`, `python/tests/test_library.py`,
`python/pyproject.toml`, `README.md`, `library/README.md`, `library/generated/README.md`,
`library/approved/README.md`, `library/examples/generated/example.straight-segment.cfd-pr1.json`,
`library/examples/approved/example.sudden-expansion.borda-carnot.json`.

## Validation
Revision 2, local (Linux, Python 3.13), on `a5324b32`:
- `cd python && python -m pytest -q`: **92 passed** (37 existing, 55 library).
- Clean virtual environment, as CI installs: `v/bin/pip install -e '.[test]' && v/bin/python -m pytest -q`:
  **92 passed** (jsonschema 4.26.0).
- Reproduced review failures first, then fixed: `check_use` accepted area ratio 0.25 for the 0.1296 record; a
  sudden expansion with downstream velocity, no geometry and NaN K was admitted to the approved store. Both are
  regression tests now (`test_b1_*`, `test_b2_*`). `test_b3_python_ci_runs_on_library_changes` failed before the
  workflow change and passes after it.
- Mutation checks (each restored): disabling single-point geometry (1 test fails), `check_use` geometry (2),
  non-finite check (3), reference-velocity rule (2), superseded exclusion (1).

Revision 1, on `5c0a1f0d`: 70 passed; mutation checks on gross/excess consistency and store state; wheel contains the
schema. GitHub at `88aadd0b`: Build (Windows), Python tests, SPDX PASS. Independent review 1 (GPT) reproduced the
70 passing tests.

Not run: CFD (out of scope for WP0). Hosted CI for revision 2: see the PR description.

## Unresolved, risks
- No published reference selected: needs the licensed copies (owner action), recorded in
  `Reference-Selection-Criteria.md` before WP3.
- Sudden-expansion acceptance band (plan section 6) still to be set before WP2 results.
- The network solver is not in this repository; the convention must be adopted where it is implemented.
- Exact v2606 low-Re wall BCs to confirm before WP1.

## Next step
Owner review of this PR. After merge: closeout; then the reference selection (owner) and WP1 (wall-resolved straight
pipe at D = 0.125 m, U = 3.2595 m/s) on a new branch, starting with the v2606 low-Re wall BC check.

## Review log

### Review 1 - GPT, 2026-12-19, at `88aadd0b`
Supplied by the owner. Architecture and K convention approved; changes requested. Failures B1 and B2 were reproduced
locally before fixing.

| Finding | Disposition |
| --- | --- |
| B1 scalar applicability vs formula validity | Fixed: single-point geometry and flow ratio, justified Re range, `formula` block |
| B2 fitting-specific geometry, velocity, L_eq; non-finite numbers; keep negative K | Fixed: `FITTING_RULES`, `PARAMETER_DOMAINS`, finiteness checks; negative K test |
| B3 `library/**` in CI path filters | Fixed |
| S1 active approved selection | Fixed: `active_approved`, `load_active_approved` |
| S2 validation use vs redistribution in C7 | Fixed: C7a required, C7b recorded |
| S3 extraction verification vs physical agreement | Fixed: K-Convention section 5, `friction_basis = cfd_measured` |

