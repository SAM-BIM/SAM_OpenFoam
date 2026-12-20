# MVP plan in the repository and agent setup aligned with SAM_Tas - Q4 (2026-12-20)

Status: implemented on `claude/mvp-plan-agent-setup`; owner review required. Not merged.
Kind: documentation and repository setup (internal continuity record; excluded from release promotions by `AGENTS.md`).
Base: `sow/2026-Q4` at `086d9fa` (closeout of PR #3).
PR: the live PR for this branch in `SAM-BIM/SAM_OpenFoam`.
Tested content SHA: `ab345da27581745940ec75ad8f572745696f409b` (revision 1). Revision 2 (review 1) changes `cleanup.yml` and
this record; its tested content SHA is `af4197ded605287de8dcf595b066c0fa38762048`.
The final PR head and hosted check results are in the live PR description.
Reference: SAM-BIM/SAM_Tas `sow/2026-Q4` at `922044f` (read-only comparison).

## Scope

Documentation and one maintenance workflow. No product code, test, build, dependency or solver setting changed.
`PROJECT_PROGRESS.md` is not changed on this branch; its closeout follows merge. Independent of PR #4 (WP1), which
touches none of these files.

## Comparison with SAM_Tas

| Item | SAM_Tas | SAM_OpenFoam before | Action |
|---|---|---|---|
| `AGENTS.md` shared baseline | yes | same text | none. Kept the repository-specific differences: branch context (no Q3 branch), "no Grasshopper project yet", lowercase `documentation/`, the validation policy |
| `CLAUDE.md` (`@AGENTS.md` import) | yes | identical | none |
| `PROJECT_PROGRESS.md` on `sow/*` only | yes | yes; `master` carries no internal files (checked) | none |
| `.github/CODEOWNERS`, PR template, issue templates, `.editorconfig`, `COPYRIGHT_HEADER.txt` | yes | identical | none |
| SPDX check, Windows build workflows | yes | yes, plus Python tests and manual OpenFOAM validation | none |
| `.github/workflows/cleanup.yml` (weekly deletion of failed and cancelled runs older than 14 days) | yes | missing | added; conclusion pattern corrected in revision 2 (see below) |
| `Documentation/Agent-Continuity-*-Q4.md` | rollout record | none | this record |
| `.gitattributes` | pins hashed evidence and golden fixtures | none | not added: no committed evidence here is hash-checked or byte-compared |
| `.claude/` settings, agents, skills | none | none | none: the family convention is `AGENTS.md` plus the `CLAUDE.md` import |

## Changes

- `documentation/MVP-Plan-Building-Services-Learning-Tool.md` (new). The owner's MVP plan, copied from the Claude Doc
  dated 2026-12-19 on 2026-12-20:
  - the architecture diagram is redrawn as a Mermaid chart;
  - two suggestions pending in the source are listed separately and are not plan text;
  - a closing section points to the later owner decisions recorded here (MVP building, CFD outside the learner loop
    including missing K-values, excess-K convention, milestone M1 staging, reference criteria).

  Marked as a planning document to classify at release, because it includes the business model.
- `AGENTS.md`: new "Project goal" section pointing to the MVP plan. Where the Phase 4 plan or the K convention differs
  from it, they govern the CFD work.
- `.github/workflows/cleanup.yml` (new): SAM_Tas's workflow with one deliberate difference (revision 2, below).

## Revision 2 (independent review 1, 2026-12-20)

- **Defect fixed.** `delete_run_by_conclusion_pattern` was `failed|cancelled`. GitHub's conclusion value is `failure`,
  and the action matches conclusion names exactly (comma-separated list), so failed runs would have been kept. Now
  `failure,cancelled`. `retain_days: 14` and `keep_minimum_runs: 0` are unchanged.
- **Divergence from SAM_Tas.** SAM_Tas `sow/2026-Q4` (`922044f`) still carries `failed|cancelled`. It was not
  modified (out of scope; owner instruction). Recommend the owner decides whether to apply the same fix there.
- **Scheduled runs need the default branch.** GitHub runs `schedule` triggers only from the default branch (`master`).
  The weekly cleanup is therefore inactive until this workflow reaches `master` through a release promotion. Until
  then it can only be run by `workflow_dispatch` where the workflow exists on the selected ref. The default branch is
  not changed and nothing is promoted to `master` here.
- **Public exposure.** The MVP plan (including the business model) is publicly readable on this feature branch and
  will be on `sow/2026-Q4` after merge. Classify it at release promotion.

## Decisions and assumptions

- The repository copy is a dated snapshot, not a live mirror. A change to the source plan reaches the repository by PR.
- The source link and the author byline are not copied into this public repository.
- The repository is public, so the MVP plan (including its business-model section) becomes publicly readable once
  pushed. The owner asked for it to be stored here.

## Validation

Local documentation checks (no product build or test applies):

```bash
base=086d9fa
tested=ab345da27581745940ec75ad8f572745696f409b
final=$(git rev-parse HEAD)
for revision in "$tested" "$final"; do
  git diff --check "$base" "$revision"; echo "check $revision exit=$?"
  git diff --name-only "$base" "$revision"
  git diff --quiet "$base" "$revision" -- PROJECT_PROGRESS.md; echo "progress $revision exit=$?"
done
git diff --name-only "$tested" "$final"
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/cleanup.yml'))"
```

Result at the tested SHA (2026-12-20, Linux):
- `git diff --check` exit 0, and `PROJECT_PROGRESS.md` is unchanged;
- changed files: `.github/workflows/cleanup.yml`, `AGENTS.md`, the MVP plan (plus this record);
- no CR and no BOM, final newline present;
- every `documentation/` path named in `AGENTS.md` and the MVP plan exists, as does `library/`;
- `cleanup.yml` parses as YAML;
- the MVP plan text matches the source doc section by section, with pending suggestions excluded;
- the refinement facts were checked against the merged Phase 4 plan.

Revision 2 check: `grep delete_run_by_conclusion_pattern .github/workflows/cleanup.yml` shows `failure,cancelled`; YAML
parses; `git diff --check` clean; only `cleanup.yml` and this record changed. The workflow has not run (scheduled runs
need the default branch; manual dispatch not run). Whether the action deletes `failure` runs is NOT RUN, based on the
action's documented conclusion values.
The hosted checks are in the PR description.

## Remaining decisions and next step

- Owner review and merge decision.
- After merge: a docs-only `[skip ci]` closeout in `PROJECT_PROGRESS.md` on `sow/2026-Q4` with the merge SHA.
  Branch cleanup is the owner's, because this session cannot delete remote branches.
- Not done here: the two pending suggestions in the source doc await the owner's accept or reject. The GitHub
  repository description can only be set by the owner, under About on the repository page.
