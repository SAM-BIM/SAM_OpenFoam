# Project progress: SAM_OpenFoam (2027-Q1)

Last updated: 2026-12-29. Active quarter: `sow/2027-Q1`. Frozen quarter: `sow/2026-Q4`.

This file starts the 2027-Q1 record. It does not repeat Q4 history: read the frozen Q4 record with `git show e20938d4c9a34e24a6919ca98b93f0d637c6dcc3:PROJECT_PROGRESS.md`.

## Closeout: SAM_OpenFoam#15 (2027-Q1 bootstrap) - 2026-12-29

- **PR/status:** [SAM_OpenFoam#15](https://github.com/SAM-BIM/SAM_OpenFoam/pull/15) merged into `sow/2027-Q1` at `7086f7f91678b22c0a3cf213a1f013ad205a27f8` on 2026-12-29, on the owner's instruction.
- **Work:** agent files restored from Q4 with 2027-Q1 references (stale Q4 wording corrected before merge), progress record started, 53 deferred internal files removed (lists in the PR).
- **Validation:** PR checks passed; post-merge runs: [Build (Windows) success](https://github.com/SAM-BIM/SAM_OpenFoam/actions/runs/52579791505).
- **Remaining gaps:** no review was posted. Removed files remain on `sow/2026-Q4`.
- **Follow-up:** keep `sow/2027-Q1` open until the end of March 2027, then release to `master` through `release/2027-Q1` without the internal agent files.

## Frozen Q4 reference

- Frozen branch: `sow/2026-Q4` at `e20938d4c9a34e24a6919ca98b93f0d637c6dcc3`. Do not commit to it, except a post-merge docs-only closeout the owner has approved.
- Q4 release: `master` at `50cd7e2077ebd0a876d69d5136e4e1e795d0a19f` after [SAM-BIM/SAM_OpenFoam#14](https://github.com/SAM-BIM/SAM_OpenFoam/pull/14) (release PR, merged by the owner).

## Unfinished work carried into 2027-Q1

- Exact v2606 low-Re wall boundary conditions (before WP1).
- Elbow reference source and its licence (WP0): owner selects the published reference.
- Production three-mesh study not run; sudden-expansion acceptance band open.

## Log

- 2026-12-29: `sow/2027-Q1` created from `master`. `AGENTS.md` and `CLAUDE.md` restored from the frozen Q4 commit; quarter references updated. Deferred internal documents removed in the bootstrap PR (lists in its description).
