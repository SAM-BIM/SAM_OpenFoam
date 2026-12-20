# PR0 - Phase 0 SAM_UI ductwork architecture and reference networks - PR record

Base: `sow/2026-Q4` (`b374af4`). Branch: `claude/trusting-clarke-g17iz7`. Draft PR #8 into `sow/2026-Q4`.
Tracking issue: https://github.com/SAM-BIM/SAM_OpenFoam/issues/7. **Validated content SHA:
`d767f53c82a62bd7e9b83f4c9ca93986839a0445`.** Record-only commits follow; the final PR head and hosted checks are in
the PR description. Merge needs owner approval (AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status

Draft, review fixes tested and awaiting owner review. Owner authorised PR0 only (2026-12-20). Documentation, a Python verification
module, test data and tests. **No C# code, no change to any other repository, no CFD, nothing merged.**

## Work

- `documentation/Phase0-SAM_UI-Ductwork-Architecture.md`: the Phase 0 architecture and gap assessment, revision 2.
  The complete proposal (evidence, gap list, responsibilities, ribbon, 2D/3D sync, milestones, prototype, testing,
  risks) plus:
  - review finding 1, persistence (section 4): `IAirMovementObject` rejected with evidence; `IAnalyticalEquipment`
    recommended; data in `SAM.Analytical`; separate persistence-prototype milestone M1;
  - finding 2, statuses complete / incomplete / invalid (section 5);
  - finding 3, physical fitting geometry (section 6);
  - finding 4, the corrected zero-length regression, with a sudden-expansion counterexample;
  - finding 5, supply/extract independence and network vs unit pressure (section 7);
  - finding 6, cache invalidation (section 9);
  - owner decisions D1-D6 (section 10);
  - the early read-only 2D/3D visual prototype as milestone M3, after the network model and independent of the
    solver;
  - outstanding engineering decisions E1-E11 (section 16).
- `documentation/Duct-Network-Hand-Calculations.md`: networks A (straight run, coincident planes, finite straight
  segment as fitting), B (bend with tangent trimming, zero-length sudden expansion with a non-zero loss; overlap made
  invalid) and C (dividing and combining tees, independent supply/extract index runs, damper Δp; incomplete with a
  missing coefficient or an unestablished duty; a loop made invalid). Calculated without samfoam; the awk appendix
  reproduces every figure.
- `python/samfoam/duct_reference.py`: a reference evaluator for small tree networks. Verification tooling, not the
  product solver. Uses `samfoam.physics` (Colebrook, Darcy-Weisbach). Implements the statuses, centreline trimming,
  overlap detection, reference velocities per K-Convention §4, and a CLI that writes the vectors.
- `python/tests/data/duct_reference_networks.json` (definitions plus transcribed hand values; synthetic coefficients
  labelled `synthetic-test-only`), `python/tests/data/duct_reference_vectors.json` (generated vectors for the future
  C# solver), `python/tests/test_duct_reference.py` (43 cases including the 12 review regressions).
- `README.md`: pointer to the reference vectors and the architecture. `documentation/MVP-Plan-Building-Services-Learning-Tool.md`:
  "Refinements" entry for Phase 0 and D1-D4.

## Decisions and assumptions

- Owner (2026-12-20):
  - D1 persistence prototype first;
  - D2 SAM_UI WPF is the MVP desktop interface;
  - D3 approved coefficients for engineering results, synthetic in tests only;
  - D4 smooth, ρ 1.204 kg/m³, ν 1.516e-5 m²/s, 20 °C;
  - D5 apartment fixture planned, not created;
  - D6 Ventilation tab and docked panel.
- The hand calculations are independent of the Python implementation: separate arithmetic (awk); the Python result is
  compared with transcribed values, not with itself.
- Tee legs have zero length in the reference networks (tee L_eq is provisional, K-Convention §3); stated in the
  documents.
- Supply/extract: tee K per direction on the combined-flow velocity; required network pressure excludes unit
  internals and the outdoor-air and exhaust ducts.
- The K-Convention text is unchanged: its regression case 1 already limits K = 0 to coincident reference planes in
  a straight pipe. Revision 1 of the proposal had generalised it; revision 2 corrects that.

## Files changed

`documentation/Phase0-SAM_UI-Ductwork-Architecture.md` (new), `documentation/Duct-Network-Hand-Calculations.md` (new),
`documentation/Phase0-Architecture-PR.md` (new, this record), `python/samfoam/duct_reference.py` (new),
`python/tests/test_duct_reference.py` (new), `python/tests/data/duct_reference_networks.json` (new),
`python/tests/data/duct_reference_vectors.json` (new), `README.md`, `documentation/MVP-Plan-Building-Services-Learning-Tool.md`.

## Validation (local, at `f31506df`)

| Check | Command | Result |
| --- | --- | --- |
| Python unit tests | `cd python && python -m pytest -q` | PASS, 242 passed (211 existing + 31 new); also in a clean venv with `pip install -e .[test]` (Python 3.13) |
| Vectors regenerate exactly | `cd python && python -m samfoam.duct_reference tests/data/duct_reference_networks.json tests/data/duct_reference_vectors.json`, then `git diff --exit-code` | PASS (also `test_committed_vectors_regenerate_exactly`, `test_cli_writes_the_committed_vectors`) |
| Hand calculations reproduce | awk appendix of `Duct-Network-Hand-Calculations.md` | PASS: A1 7.39905, B1 5.29967, S1 5.96707, S2 10.88460, E1 7.94978, E2 6.72731 Pa |
| Mutation checks (temporary, reverted) | remove bend trimming / use the downstream velocity for the expansion / report "complete" despite findings | each caught: 6, 4 and 6 tests fail |
| Docs | `git diff --check`; JSON parse; existence of every referenced repository path | PASS |

Hosted checks: see the PR description (Build (Windows), SPDX, Python tests). Not run: anything in C#, SAM_UI,
SAM_Systems or SAM; OpenFOAM (not affected; production CFD on hold).

## PR #8 review follow-up (20 December 2026)

[Issue #7 findings](https://github.com/SAM-BIM/SAM_OpenFoam/issues/7#issuecomment-7886695435) addressed in
`014cbdf` and `d767f53`. Missing, null or duplicate tee roles return invalid without numbers. Supplied fitting
coefficients require a nonblank source. Missing K on a valid path remains incomplete. Fully known path totals
survive, while the network index, required pressure and damper pressures remain unavailable.

The existing Python evaluator is a verification tool only. SAM application code and the SAM_Systems solver stay
in C#. Consume the committed JSON vectors directly in C# tests. No Python runtime is needed by SAM.
The 24/16 L/s synthetic tee fixture remains separate from the provisional 25/15 L/s SD5-9 research case.

GitHub checks on `d767f53` passed (Windows build, SPDX and [Python tests](https://github.com/SAM-BIM/SAM_OpenFoam/actions/runs/50625674635)).
The hosted run used `python -m pip install -e .[test]` and `python -m pytest -q` from `python/`.
All 254 cases passed, including vector regeneration. No local rerun for this revision. The runner reported a
Node.js 20 deprecation warning for checkout and setup-python. No workflow or CFD changes.

## Unresolved issues and risks

- Engineering decisions E1-E11 (architecture section 16), mainly:
  - E1/E2 persistence family and terminal binding (M1);
  - E3 tee L_eq and coefficient form;
  - E5 close-coupling threshold;
  - E6 the unit boundary.
- The approved fitting library is empty, so any real design result stays **incomplete** until approved records exist
  (D3; fitting library v1).
- SAM_Tas was not inspected; M1 must check its round-trip.
- Persistence behaviour for unloaded assemblies is inferred from `Core.Query.Type`/`Create.IJSAMObject`, not tested
  (M1).
- Open PR #6 (another session, `documentation/WP3-Elbow-Reference-Review.md`) touches no file of this PR.

## Next step

Owner review and merge decision. After merge: `PROJECT_PROGRESS.md` closeout on `sow/2026-Q4`,
update tracking issue #7, then M1 (persistence prototype in SAM). Suggested setup: Opus, high effort, new session,
Plan mode, then Build. M1 is cross-repository persistence work with compatibility risk.
