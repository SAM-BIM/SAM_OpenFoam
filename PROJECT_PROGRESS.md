# PROJECT_PROGRESS

## Q4 release merged into master (SAM_OpenFoam#14) - 2026-12-29

- **PR/status:** [SAM_OpenFoam#14](https://github.com/SAM-BIM/SAM_OpenFoam/pull/14) merged into `master` at `50cd7e2077ebd0a876d69d5136e4e1e795d0a19f` on 2026-12-29.
- **Work:** promoted `release/2026-Q4` (`ce9240fce02861d34294978d09c3cef148e6a28e`) into `master` with a merge commit. The merge tree equals the release tree.
- **Decisions:** the release branch is `sow/2026-Q4` without the internal agent and continuity files; other internal-looking documentation is retained, and non-essential documentation housekeeping is deferred to Q1 (owner, 2026-12-29).
- **Validation:** push-to-`master` runs on the merge commit: [Python tests success](https://github.com/SAM-BIM/SAM_OpenFoam/actions/runs/52560283635), [Build (Windows) success](https://github.com/SAM-BIM/SAM_OpenFoam/actions/runs/52560283611).
- **Remaining gaps:** Not done, as instructed: installer, tags, publication, deployment, quarter freeze, Q1 bootstrap. `sow/2026-Q4` and `release/2026-Q4` are kept.
- **Follow-up:** none for this merge. Installer, tags and publication remain a separate owner decision.

## Goal

Headless OpenFOAM pipeline that computes local pressure-loss coefficients (K) of
duct fittings and stores them in a traceable library. First consumer: a ventilation
design and balancing course (building services learning tool).

## Decisions

- Solver: OpenFOAM v2606 (openfoam.com line), pinned Docker image. Reason: reproducible
  runs on any machine; classic `simpleFoam` workflow matches published validation cases.
- Driver: Python, standard library only; unit tests run without OpenFOAM.
- Repository created from SAM_Template. Kept: licence files, Directory.Build.props, CI,
  SPDX check, two C# projects (SAM.Core.OpenFoam, SAM.Analytical.OpenFoam, empty for now).
  Dropped for now: Geometry and Grasshopper projects. Not copied: committed `obj/` and
  `.vs/` folders from the template (build output, should not be in git).
- Branch model as other SAM-BIM repositories: `master` is the product line without internal files;
  `AGENTS.md`, `CLAUDE.md` and this file live on `sow/2026-Q4`. Initial commit `699d9370`.
- Validation order: straight pipe → 90° elbow → Re sweep → tee → library format.

## Done (2026-12-19)

- `python/samfoam/physics.py`: Colebrook, Haaland, Darcy–Weisbach, hydraulic diameter,
  K extraction, inlet k/omega, y+ helpers.
- `python/samfoam/straight_pipe.py`: O-grid blockMesh round pipe, kOmegaSST + wall
  functions, area-averaged p on two cutting planes (40D, 55D of 60D), yPlus and
  solverInfo function objects, case manifest (`samfoam_case.json`).
- `python/samfoam/validate_pipe.py`: write / run (docker or native) / check CLI;
  PASS needs |f error| ≤ 5 % and Δp drift < 0.1 % over the last 10 % of samples.

## 2026-12-19 closeout: PR #1, straight-pipe first OpenFOAM run (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/1, base `sow/2026-Q4`, merge commit `ba7faf40`
  (merge commit, owner-approved). Tested content SHA `4fc1f055`; final head `689821ec` (record and evidence only).
- Status: merged. The straight pipe runs end to end in OpenFOAM v2606 and passes against smooth Colebrook at one
  coarse mesh. Not a mesh-independent validation.
- Work: first real run exposed two wrong assumptions, both fixed: `opencfd/openfoam-default` has no 2606 tag
  (default image now `opencfd/openfoam-run:2606`); v2606 `cuttingPlane` needs `pointAndNormalDict`. Regression
  test added (fails with the old syntax).
- Files: `python/samfoam/straight_pipe.py`, `python/samfoam/foam.py`, `python/tests/test_straight_pipe.py`,
  `README.md`, `documentation/StraightPipe-First-Run-PR.md`, `documentation/straight-pipe-evidence/mesh-0.75/`.
- Result (mesh level 0.75, Re 65 963, 126 720 cells, wall functions): f_CFD 0.018996 vs Colebrook 0.019656
  (-3.4 %, tolerance 5 %); converged by residualControl at iteration 333 (about 3.5 min, one core); wall y+
  30.3-51.7. Hand check of the extraction reproduces f_CFD. Run twice, identical.
- Validation: local `cd python && python -m pytest -q` 37 passed; local Docker run
  `python -m samfoam.validate_pipe all ../runs/pipe_c --mesh-level 0.75 --iterations 3000 --mode docker` PASS
  (image pulled from `mirror.gcr.io/opencfd/openfoam-run:2606`, digest `sha256:4229997e...7eeb`). GitHub at
  `689821ec`: Build (Windows) PASS, Python tests PASS, SPDX PASS. Independent review (GPT, supplied by the owner):
  ready to merge; reran the unit tests and reproduced f_CFD from committed data.
- Not run: manual "OpenFOAM validation" workflow; mesh and Re study.
- Decisions: plan for the next stage is draft PR #2 (wall-resolved SST proposed, not yet decided or implemented).

## 2026-12-19 closeout: PR #2, Phase 4 plan (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/2, base `sow/2026-Q4`, merge commit `bf704a68`
  (owner-approved). Final head `2df4cb8f` (revision 4); revision 3 `ed1a76a5` was the independently reviewed text.
- Status: merged planning document, nothing implemented. File:
  `documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md` (review log in its section 10).
- Decisions (owner, 2026-12-19): library K is **excess K**, friction counted once by the network solver over the full
  centreline length; tees referenced to combined-flow velocity; source conversions documented per record; elbow band
  +/-10 % or +/-0.02 (provisional); wall-resolved SST (y+ <= 1) for library values; generated and approved
  coefficients in separate stores; CFD never in the learner loop.
- MVP building (owner): 85 m2 two-bedroom apartment, 40 l/s per side MVHR, 100/125 mm rigid ducts, Re 6 700-26 900.
- Milestone M1: WP0 convention + data contract + reference criteria; WP1 wall-resolved straight pipe at D = 0.125 m,
  U = 3.2595 m/s, Re about 26 876 (three meshes, all directions refined); WP2 extraction machinery (developed inlet,
  straight-pipe regressions, sudden expansion); WP3 one 90-degree R/D = 1 elbow. Re 7 000-30 000 coverage after M1.
- Validation: documentation only; GitHub Build (Windows) and SPDX PASS at `2df4cb8f`. Independent reviews 1-3 (GPT,
  supplied by the owner); review 3 approved revision 3 to merge.
- Open: exact v2606 low-Re wall BCs (before WP1); elbow reference source and its licensing (WP0).

## 2026-12-19 closeout: PR #3, WP0 K convention and fitting library contract (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/3, base `sow/2026-Q4`, merge commit `feff2c61` (owner-approved).
  Tested content `a5324b32` (revision 2); final head `3b9d8970` (record only). Record:
  `documentation/WP0-K-Convention-Library-Contract-PR.md`.
- Status: merged. Documentation, schema, validation code, CI filter, tests. No CFD.
- Work: `documentation/K-Convention.md` (normative: library K is excess K; friction counted once by the network
  solver over the full centreline length; CFD records use the case's measured f; extraction verification kept apart
  from agreement with Colebrook; two straight-pipe regression cases; L_eq and reference velocity per type);
  `python/samfoam/schema/fitting-record.v1.schema.json` (v1.0.0); `python/samfoam/library.py` (finite numbers,
  fitting rules, gross/excess consistency, single-point scalar applicability, generated/approved stores, licensing
  gate, active approved selection, `check_use`); `library/` stores (empty) and two example records;
  `documentation/Reference-Selection-Criteria.md` (C7a validation use required, C7b redistribution recorded);
  `library/**` added to the Python CI path filters; jsonschema as optional extra.
- Validation: local `cd python && python -m pytest -q` 92 passed (also in a clean venv with `.[test]`); reproduced
  review failures turned into regression tests; mutation checks on seven rules. GitHub at `3b9d8970`: Build
  (Windows), Python tests, SPDX PASS. Independent review (GPT, supplied by the owner): revision 1 changes requested,
  revision 2 approved.
- Decisions: CFD records use `friction_basis = cfd_measured` (refines the plan's Colebrook f for CFD records);
  schema v1 = one operating point per record; L_eq for reducers and tees provisional.
- Open actions: published elbow reference selection (owner, licensed copies; criteria document); sudden-expansion
  acceptance band before WP2 results; v2606 low-Re wall BCs (start of WP1).

## 2026-12-20 closeout: PR #4, WP1 low-Re wall BCs and local mesh-study driver (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/4, base `sow/2026-Q4`, merge commit `3c759d6e` (owner-approved,
  merge commit). Final head `6cb4ab90` (record only); tested content `116f4ce` (revision 5). Record:
  `documentation/WP1-LowRe-Wall-BCs-PR.md`.
- Status: merged. WP1 item 1 done; the three-mesh study (WP1 items 2-7) is prepared for local execution and NOT RUN.
  **Production CFD is on hold** until the owner releases it.
- Work: v2606 low-Re wall set verified against sources and on a real v2606 run (k `fixedValue 0`, omega
  `omegaWallFunction` with `blending stepwise`, nut `nutLowReWallFunction`); `python/samfoam/verify_wall_bcs.py`
  (hardened data checks); `python/samfoam/mesh_study.py` (`plan|write|run|check|all|collect`, pilot/production
  separation, study record and case hashes, mesh validation, WP1 gates, Celik GCI); `straight_pipe.py` wall-resolved
  mode and preset; `foam.py` readers and parallel runs; guide `documentation/WP1-Mesh-Study-Local-Run.md`; pilot and
  smoke evidence under `documentation/wp1-evidence/`.
- Decisions: Python driver run locally by the owner; production study only; no extrapolation when mesh validation or
  pressure history is incomplete (10 consecutive samples at the write interval; final sample at the last scheduled
  write at or before solver end); acceptance requires production, refinement ratio >= 1.3, p in 0.5-3.
- Validation: local `cd python && python -m pytest -q` 211 passed (re-run on the PR head `6cb4ab9` by this session,
  and by independent review); GitHub Build (Windows), Python tests, SPDX PASS at `6cb4ab9`. Review 5 (GPT) approved
  revision 5: false-pass reproductions (gap in all planes, monitors stopping at 150 vs 300, solver 250 vs monitors
  240) rejected; solver 245 / monitors 240 accepted. Pilot (v2606, 4 cores) is pipeline evidence only, not physics:
  acceptance correctly fails (pilot, ratio 1.299, flow still developing). OpenFOAM was not re-run in review.
- Open: production three-mesh study not run; published elbow reference selection; sudden-expansion acceptance band.

## 2026-12-20 closeout: PR #5, MVP plan and agent setup aligned with SAM_Tas (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/5, base `sow/2026-Q4`, merge commit `1a867c40` (owner-approved,
  merge commit). Final head `a08f17e5` (record only); tested content `af4197d` (revision 2). Record:
  `documentation/Agent-Continuity-Alignment-Q4.md`.
- Status: merged. Documentation and one maintenance workflow; no product code, test or solver change.
- Work: `documentation/MVP-Plan-Building-Services-Learning-Tool.md` (dated snapshot of the owner's plan);
  `AGENTS.md` "Project goal" section; `.github/workflows/cleanup.yml` (weekly deletion of old failed/cancelled runs).
- Decisions: review 1 found `delete_run_by_conclusion_pattern: failed|cancelled` would never match GitHub's `failure`
  conclusion; corrected to `failure,cancelled`. SAM_Tas still has the old pattern (not modified; owner to decide).
  Scheduled workflows run only from the default branch (`master`), so weekly cleanup is inactive until the workflow is
  promoted by a release; default branch unchanged, nothing promoted.
- Validation: GitHub Build (Windows) and SPDX PASS at `a08f17e5`; Python tests path-filtered, did not run. Local doc
  checks (`git diff --check`, YAML parse, link existence) PASS. The cleanup workflow itself has NOT RUN.
- Risks: the MVP plan (incl. business model) is public on the repository; classify it at release promotion.

## 2026-12-20 closeout: PR #8, PR0 Phase 0 SAM_UI ductwork architecture and reference networks (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/8, base `sow/2026-Q4`, merge commit `e2d3e2c6` (owner-approved,
  merge commit pinned to head `d74bd3f6`). Validated content `d767f53c` (revision 2, owner review fixes); revision 1
  `f31506df`. Record: `documentation/Phase0-Architecture-PR.md`. Tracking issue: #7 (milestones M0-M11).
- Status: merged. M0 (MVP Phase 0 for the duct network and learner interface) done. Documentation, a Python
  verification module, test data and tests. No C#, no other repository, no CFD.
- Work: `documentation/Phase0-SAM_UI-Ductwork-Architecture.md` (architecture and gap assessment, revision 2 with six
  independent-review findings); `documentation/Duct-Network-Hand-Calculations.md` (networks A-C, computed without
  samfoam, awk appendix); `python/samfoam/duct_reference.py` (reference evaluator; verification tool only, the product
  solver stays C#); `python/tests/data/duct_reference_{networks,vectors}.json` (synthetic coefficients labelled
  test-only; vectors for the future C# solver tests); `python/tests/test_duct_reference.py` (43 cases); README and MVP
  plan refinements.
- Decisions (owner, 2026-12-20): D1 persistence prototype first (data in SAM.Analytical, calculations in SAM_Systems,
  unless the prototype shows safe cross-application round-trip; `IAirMovementObject` rejected, `IAnalyticalEquipment`
  candidate); D2 SAM_UI WPF is the MVP desktop interface; D3 approved coefficients only for engineering results,
  synthetic in tests only; D4 smooth, rho 1.204 kg/m3, nu 1.516e-5 m2/s, 20 degC; D5 seven-space apartment fixture
  planned, not created; D6 Ventilation ribbon tab and docked results panel. Statuses complete / incomplete / invalid:
  no index run, network pressure or damper pressure unless complete.
- Validation: local `cd python && python -m pytest -q` 254 passed at `d74bd3f6` (this session; 242 at `f31506df`);
  vectors regenerate byte-identically; mutation checks caught. GitHub Build (Windows), SPDX, Python tests PASS at
  `d74bd3f6`. Owner review (issue #7) recomputed the six published totals independently (bisection Colebrook) to
  0.00001 Pa; its three follow-ups (tee-role validation, nonblank coefficient source, incomplete docstring) fixed in
  `014cbdf`/`d767f53`.
- Open: engineering decisions E1-E11 (architecture section 16); approved fitting library empty, so real designs stay
  incomplete until approved records exist; SAM_Tas round-trip not inspected (M1); owner's proposed plan amendment on
  issue #7 (cross-sections, SD5-9 tee check, coefficient screening, Revit export, experimental validation) not yet
  folded into the architecture document.

## 2026-12-21 closeout: PR #9, Phase 0 architecture revision 3 (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/9, base `sow/2026-Q4`, merge commit `88062d90` (owner-approved,
  merge commit pinned to head `6b1ad782`). Validated content `18adf8e4`; final head `6b1ad782` (record only).
  Record: `documentation/Phase0-Plan-Amendment-PR.md`. Tracking issue: #7.
- Status: merged. Documentation only. No code, no other repository, no CFD.
- Work: `documentation/Phase0-SAM_UI-Ductwork-Architecture.md` revision 3 folds in the owner's issue #7 plan
  amendment: port cross-section rule (section 6; circular MVP, rectangular fields reserved, never choose a round
  coefficient by hydraulic diameter alone), M2-M5 scope, risks R16-R18, decisions E12-E14, new section 17 (SD5-9 tee
  arithmetic check, DFDB Lite comparison, tee completeness rule, coefficient screening, Crane TP-410 gap, CIBSE Guide C
  (2007) section 4.9 as a candidate source, read-only SAM_Revit export, experimental validation plan).
- Decisions: none new. D1-D6, milestone order and the production-CFD hold unchanged. Guide C is a candidate source
  only (criteria C1-C7b not assessed; tables 4.10-4.11 and Guide B2 not read for values). No licensed values committed.
- Validation: SD5-9 arithmetic recomputed (straight 0.3935 Pa, branch 7.0332 Pa; issue #7 says 7.0333, rounding).
  GitHub at `6b1ad782`: Build (Windows) PASS, SPDX PASS; Python tests workflow did not run (no Python change). No
  review comments. NOT checked: SD5-9 coefficients against ASHRAE, the Crane and `fluids` links, local Python tests.
- Open: E12 (Crane diameter vs area ratio), E13 (source friction reconciliation), E14 (home of the Revit export spec);
  Guide C validation-use licence (C7a, owner); CIBSE Guides are machine-local
  (`C:\Users\michal\Documents\Standards\CIBSE Guides`), so another laptop needs its own copy.
- Branch `claude/phase0-plan-amendment-cibse` deleted on GitHub (lease-guarded, head `6b1ad782`, fully merged, no open PR on it) and locally.

## 2026-12-22 closeout: PRs #10, #11, #12, duct CFD screening prototypes (merged)

- PRs: https://github.com/SAM-BIM/SAM_OpenFoam/pull/12, base `sow/2026-Q4`, merge commit `be80c204` (owner-approved, merge
  commit pinned to head `3613c251`). Its branch contained all commits of
  https://github.com/SAM-BIM/SAM_OpenFoam/pull/10 (head `cc458b75`) and
  https://github.com/SAM-BIM/SAM_OpenFoam/pull/11 (head `8b5ca713`), so the same merge brought both in. Tracking issue: #7.
- Status: merged as **screening evidence only**. No CFD coefficient may enter the library or the solver. The owner paused
  further CFD work, including the supply tee, on 2026-12-22.
- Work: `python/prototypes/` (single-fitting and drawn-network CFD, drawings), `python/tests/test_drawn_network.py`, and
  evidence in `documentation/{fitting-feasibility,network-cfd,bend-loss}-evidence/`. No change to `samfoam`, the library, the
  schemas or the workflows. Records: `Fitting-CFD-Feasibility-PR.md`, `Network-CFD-vs-Hand-Calcs-PR.md`,
  `Bend-Loss-Check-PR.md`. Handover: `Agent-Continuity-Duct-CFD-Q4.md` (all in `documentation/`).
- Findings: CFD network loss is 1.1 % below (A1) and 6.7 % above (B1) the hand calculation with reference coefficients. The
  round R/D = 1 bend is 13 % above Ito's formula at Re 100 000 and 24 % at Re 26 876; the mesh is not the cause, and the
  low-flow part is unexplained.
- Validation: validated contents `c43b9dda` (#10), `215cfd0f` (#11), `a817afd0` (#12); the commits after `a817afd0` change documents
  only. CFD was run locally in Docker and not rerun for the merge. The four open PRs merged together: 281 Python tests passed
  locally on 2026-12-22. GitHub Build (Windows), Python tests and SPDX PASS at `3613c251`. No code review of the prototypes was done.
- Open: cause of the low-flow bend difference; Ito (1960) not read; standard CFD settings not decided by the owner; no
  third mesh for the networks; no tee meshing method and no publishable measured tee data found.
- Next step: none for CFD until the owner resumes it; then section 7 of the handover.

## 2026-12-22 closeout: PR #6, elbow reference review and reference-dataset format (merged)

- PR: https://github.com/SAM-BIM/SAM_OpenFoam/pull/6, base `sow/2026-Q4`, merge commit `5ed3765d` (owner-approved, merge commit
  pinned to head `6bc4fd51`). Record: `documentation/WP3-Elbow-Reference-Review.md`, section 9.
- Status: merged as **provisional** evidence. No reference is selected or frozen; the acceptance criteria are unchanged.
- Work: literature review for the R/D = 1 elbow; `python/samfoam/reference_data.py` with
  `schema/reference-dataset.v1.schema.json` and tests; `library/reference-data/` with 14 datasets.
- Decisions: reference datasets are separate from library records and the solver never reads them. Values are committed only
  for the Ito correlation evaluated by SAM and the CC-BY-4.0 Eindhoven measurements; the other 12 datasets carry metadata only.
- Validation: tested content `6bc4fd51` (223 tests locally); combined with #12, 281 passed locally on 2026-12-22. Licence scan of
  the 14 files: the 12 withheld datasets have empty data series. GitHub Build (Windows), Python tests and SPDX PASS at `6bc4fd51`
  (run on 2026-12-20, before #12 merged). No CFD.
- Open: the owner reads Ito and Idelchik and selects the reference; Lindab permission and ALNOR terms; the withheld values are
  machine-local (`library/reference-data/local/`, git-ignored) and not in Git.
- Next step: owner fills the record template in `documentation/Reference-Selection-Criteria.md` section 4.

## Validation status

| Check | Result |
| --- | --- |
| Python unit tests (281) | PASS (local, 2026-12-22, PRs #6 and #12 combined) |
| blockMesh / checkMesh | PASS (local Docker, v2606; Mesh OK) |
| simpleFoam convergence | PASS (converged at iteration 333, residualControl) |
| f_CFD vs Colebrook | PASS at one coarse mesh (-3.4 %); mesh independence NOT RUN |
| C# solution build | PASS (GitHub Build (Windows)) |
| Manual OpenFOAM workflow on GitHub | NOT RUN |
| WP1 production three-mesh study | NOT RUN (on hold; pilot pipeline check only) |

## Open issues and risks

- Docker Hub digest of `opencfd/openfoam-run:2606` not compared (Docker Hub rate-limited this environment; a
  mirror digest was recorded). Pin by digest.
- The -3.4 % friction difference is unexplained; not attributed to the turbulence model until inlet, mesh,
  geometry (polygonal section 0.64 % small in area) and wall treatment are separated.
- Mesh independence vs wall functions: refining drops wall y+ below 30. Decided (PR #2): wall-resolved SST
  (y+ <= 1) for library values, with systematic refinement in all directions.
- k and omega convection schemes are first-order upwind; scheme sensitivity not yet checked.
- Inlet is a uniform plug profile; the 40D development length is relied on. Fittings
  will need a mapped, fully developed inlet.
- Licensing of published K tables (e.g. ASHRAE) for redistribution: check before shipping (criteria C7a/C7b).
- Open action: select the published elbow reference (owner, licensed copies) before WP3.
- Open action: set the sudden-expansion acceptance band before WP2 results.

## Next action

M1, the persistence prototype in SAM (issue #7): cluster validity, unloaded-assembly behaviour, SAM_UI / Grasshopper / SAM_Tas
round-trip, Part F unchanged; it decides E1 and E2. Then the data model (M2) and the solver (M4). In parallel, the owner clears
fitting coefficients that may be used, because real designs stay incomplete without approved records. Suggested for M1: Opus,
High, new session, Plan mode then Build.

CFD is paused (owner, 2026-12-22). The WP1 production three-mesh study stays on hold until the owner releases it (run locally
per `documentation/WP1-Mesh-Study-Local-Run.md`). Resume other CFD work from `documentation/Agent-Continuity-Duct-CFD-Q4.md`.
Keep one open PR per line of work.
