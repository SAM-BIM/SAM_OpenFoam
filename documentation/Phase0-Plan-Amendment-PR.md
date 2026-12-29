# PR record - Phase 0 architecture revision 3: issue #7 plan amendment and CIBSE Guide C note

Base: `sow/2026-Q4` (`efb629f`). Branch: `claude/phase0-plan-amendment-cibse`. PR into `sow/2026-Q4`: see the PR
description for the number, final head and hosted checks. Tracking issue: https://github.com/SAM-BIM/SAM_OpenFoam/issues/7.
**Validated content SHA: `18adf8e41109bcdb46bdc7e205675dea2a0d4c4a`.** Record-only commits follow. Merge needs owner
approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status

Draft for owner review. Documentation only: no code, no test data, no other repository, no CFD.

## Work

`documentation/Phase0-SAM_UI-Ductwork-Architecture.md` revision 3:
- Header: revision 3; D1-D6, milestone order and the production-CFD hold unchanged.
- Section 6: port cross-section rule (shape, dimensions, local axes, A, P, D_h = 4A/P, roughness separate; circular
  only in the MVP, rectangular fields reserved; bend plane, radii, vanes, transition angles, connector shapes kept;
  never select a round coefficient by D_h alone).
- Section 12: risks R16 (source conventions differ), R17 (Crane diameter vs area ratio), R18 (licensed tables).
- Section 13: M2 (cross-sections), M3 (same derivation), M4 (SD5-9 arithmetic check, friction reconciliation),
  M5 (coefficient screening, library identity in the cache key).
- Section 16: E12 (Crane TP-410 gap), E13 (source friction reconciliation), E14 (home of the Revit export spec).
- New section 17: SD5-9 tee check, DFDB Lite comparison, completeness rule, coefficient screening, Crane gap,
  CIBSE Guide C as a candidate source, read-only SAM_Revit export, experimental validation plan.

## Decisions and assumptions

- No new owner decision. The amendment is the owner's own proposal on issue #7; this PR records it. Anything beyond
  that text is flagged as open (E12-E14) rather than decided.
- CIBSE Guide C (2007) section 4.9 was read from a machine-local copy
  (`C:\Users\michal\Documents\Standards\CIBSE Guides`, not in Git; the other laptop needs its own copy). Its stated
  convention agrees with `K-Convention.md` (excess K, full-length friction added, tee factors on the combined-flow
  velocity, "unless otherwise stated"). That is a statement about the text of section 4.9 only. The tables in sections
  4.10-4.11 and Guide B2 were **not** read for values. Guide C is **not selected** as a reference (criteria C1-C7b not
  assessed).
- No licensed values are committed. Edition, section and table numbers only.

## Validation

Documentation review, as AGENTS.md requires for a documentation change.

| Check | Result |
|---|---|
| SD5-9 arithmetic recomputed from the stated inputs (awk, ρ 1.204): V_c 3.2595 m/s, p_v 6.3958 Pa, straight 0.3935 Pa, branch 7.0332 Pa, Q_b/Q_c 0.375, V_b/V_c 0.5859375 | PASS (issue #7 says branch 7.0333; 0.0001 Pa rounding, recorded in 17.2) |
| SD5-9 coefficients (0.06152, 1.09966) against ASHRAE | NOT RUN (no source access; owner's provisional values) |
| Relative references (`K-Convention.md`, `Reference-Selection-Criteria.md`, `library/README.md`, `python/samfoam/library.py`, `check_use`, `source_conversion`) exist | PASS |
| Guide C section titles (4.9, 4.11.2 circular, 4.11.4 rectangular) and the Table 4.125 / equation 4.27 errata | PASS (read from extracted text) |
| Crane TP-410 and `fluids` links | NOT RUN (links copied from issue #7, not fetched) |
| Python tests | NOT RUN (no Python file changed; no usable Python in the shell used) |
| Hosted checks | see the PR description |

## Unresolved

- Crane diameter-ratio vs area-ratio gap (E12); source-friction reconciliation (E13); Revit export home (E14).
- Whether Guide C's licence allows validation use (criterion C7a): the owner's reading.
- The architecture document is long; section 17 repeats some of issue #7 on purpose so the repository is the record.

## Next step

Owner review, then merge into `sow/2026-Q4` and the usual `PROJECT_PROGRESS.md` closeout. Then M1, the persistence
prototype in SAM (new session; Opus, high effort, Plan mode then Build, as the PR #8 closeout recommended).
