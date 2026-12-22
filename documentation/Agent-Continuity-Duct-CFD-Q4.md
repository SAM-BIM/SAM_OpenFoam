# Handover: CFD pressure loss of ducts (Q4 2026)

For the next AI or person. Read this first, then only the record you need. Internal continuity record: it stays on `sow/*`
branches and is never promoted to `master` (AGENTS.md). State as of 2026-12-22. Check Git and the live PRs before relying on it.

## 1. Where things stand

The goal is to draw a duct network, run CFD on it, and compare the pressure loss with the hand calculation. This works for
one path of smooth round duct with bends and sudden expansions. **Everything here is screening:** no CFD coefficient may enter
the library or the solver, and nothing is tuned to match a reference.

| PR | Branch (deleted after merge) | What it gives | Record |
| --- | --- | --- | --- |
| https://github.com/SAM-BIM/SAM_OpenFoam/pull/6 | `claude/funny-tesla-zsa1cq` | Reference data for elbows and tees | `documentation/WP3-Elbow-Reference-Review.md` |
| https://github.com/SAM-BIM/SAM_OpenFoam/pull/10 | `claude/fitting-cfd-feasibility` | Single fittings: round and rectangular elbow, expansion | `Fitting-CFD-Feasibility-PR.md` |
| https://github.com/SAM-BIM/SAM_OpenFoam/pull/11 | `claude/network-cfd-vs-hand-calcs`, contains 10 | Networks A1 and B1 against the hand calculation | `Network-CFD-vs-Hand-Calcs-PR.md` |
| https://github.com/SAM-BIM/SAM_OpenFoam/pull/12 | `claude/bend-loss-check`, contains 10 and 11 | Why the bend reads high; proposed standard settings | `Bend-Loss-Check-PR.md` |

On 2026-12-22 the owner approved merging PR 12 (which contains 10 and 11) and then PR 6 into `sow/2026-Q4`, as screening evidence
only. `PROJECT_PROGRESS.md` records the merges. Start new work from `sow/2026-Q4`.

**CFD is paused (owner, 2026-12-22), including the supply tee.** The tee needs a new meshing method, and no measured tee data was found
so far that may be published to judge it against. M1 in SAM comes first. Resume only when the owner says so.

## 2. What we know, and how sure we are

| Finding | Evidence | Confidence |
| --- | --- | --- |
| Straight duct: CFD is 1.1 % below the hand calculation (A1) | Two meshes | Good |
| Network B1: CFD is 6.7 % above the hand calculation with reference coefficients | Two meshes, one flow | Good for this case |
| Adding separate fittings up works at B1's spacing (14.8 D after the bend): interaction -0.05 Pa of 6.3 Pa | Separate runs of each fitting | One case; closer fittings not tested |
| The mesh does not cause the high bend loss | Three meshes at Re 26 876: K 0.373, 0.400, 0.409 | Good |
| Ito's formula is 11 % below Ito's own measured point at R/D = 1, Re 100 000 | Point read from a graph in Crawford (2007) | Medium: one point, original paper not read |
| CFD matches the measured points at Re 100 000 (0.301 against 0.298 and 0.291) | Two meshes | Medium |
| The gap to the formula grows as flow falls: 13 % at Re 100 000, 24 % at Re 26 876 | Four flows | Good; the cause is **not known** |
| Changing between three eddy-viscosity models does not remove the gap | LaunderSharmaKE, kEpsilonPhitF | Good; an error they share is not excluded |

## 3. How to run it

Needs Docker, and Python 3.10 or newer. numpy and matplotlib are not dependencies of `samfoam`; install them in a separate environment.
Commands are for Git Bash on Windows; on Linux use `cfd-venv/bin/python` and leave out the `export`.

```
docker pull opencfd/openfoam-run@sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb
docker tag opencfd/openfoam-run@sha256:4229997e74defb81548222d511b8e3b95b98305e5df41b8e88b031813fe47eeb opencfd/openfoam-run:2606
python -m venv ../cfd-venv                                    # from the repository root; outside the checkout
../cfd-venv/Scripts/python.exe -m pip install numpy matplotlib -e "python[test]"
export MSYS_NO_PATHCONV=1                                     # Git Bash changes Docker paths without this
cd python/prototypes
PY=../../../cfd-venv/Scripts/python.exe
$PY drawn_network.py drawings/B1.json reference               # hand calculation only, no CFD
$PY network_cfd.py run elbow-Re50000:1:8:3000                 # smoke test: K_excess 0.335
$PY network_cfd.py run elbow-Re50000:1.35:14:3000:1           # finer mesh, started from mesh 1: K_excess 0.3455
```

- An argument is `<case>:<mesh level>:<cores>[:<iterations>[:<start level>]]`. Cases are in `CASES`, drawings in `drawings/`.
- Mesh level multiplies the cell count in each direction: 1, 1.35 and 1.8225 give a three-mesh study.
- Another turbulence model: `"PR10-round-elbow+LaunderSharmaKE:1:6:3000:1"`. Give the same level as start level; the k-omega SST run
  on that mesh must exist.
- `run` deletes and recreates its own case folder in `runs/network_cfd/` (git-ignored). `bend` and `compare` need the finished runs,
  so on a new computer run them again. Their results are committed in `*-evidence/`.
- Solve time on free cores: about half a minute at level 1, about half an hour at level 1.8225 with 14 cores.

## 4. Where to change what

| Need | Place in `python/prototypes/` |
| --- | --- |
| New drawing | `drawings/*.json`, then a line in `CASES` in `network_cfd.py` |
| Drawing to hand calculation | `drawn_network.py`; the calculation itself is `samfoam.duct_reference.evaluate`. Do not write a second one |
| Path, planes, what is refused | `centreline` in `network_cfd.py`; it follows one path from unit to terminal |
| Mesh | `setup` (cell sizes along the duct), `mesh_dict` (cross-section), `frame` (bending the straight mesh onto the path) |
| Turbulence model | `MODELS` and `use_model` |
| How the loss is read | `layers` and `check` |
| Measured data and chart for the bend | `ITO_POINT`, `EINDHOVEN`, `bend`, `plot_bend` |

## 5. Already tried: do not repeat

| Tried | Result |
| --- | --- |
| EBRSM (Reynolds stress) with three different starting fields | Diverged each time, removed. Try another Reynolds-stress model or solver settings, not the same again |
| LaunderSharmaKE from a uniform start with zero wall values | Crashed at once; works from the SST result with tiny wall values |
| GAMG with GaussSeidel for pressure | Up to 1000 sweeps per iteration. PCG with GAMG preconditioning needs 2 to 7 |
| Several runs that together fill all cores | All of them nearly stall. Leave a few cores free and queue the rest |
| Fine mesh from a uniform start | Very slow in long ducts. Start from the coarser result |
| Averaging a bend section without true cell areas | False pressure step at the bend exit; fixed |
| Crawford's equation 16 as printed | Does not reproduce Crawford's own figure. Do not use it |
| Comparing Eindhoven values directly | They include the friction of the bend's own length. Take it off first |
| Trusting the apparent mesh order (3.7) | Too optimistic for these schemes. Cap it at 2, and show 1 as well |
| "Failed 1 mesh checks" at Re 50 000 and above | Only high aspect ratio in thin wall cells. Always read `log.checkMesh` to confirm that is the only one |

## 6. Rules that are easy to break

- B1's published bend coefficient (0.20) and C1's tee coefficients (0.04 and 0.90) are **invented** to test arithmetic. CFD must not
  be judged against them.
- K_excess has the friction of the fitting's own length removed. Check which definition a source uses before comparing.
- Lindab, ALNOR, Idelchik and ASHRAE values may not be committed; see the licence field of each dataset in PR 6.
- Set the limits before the run, report a miss as a miss, and never change a model to fit a reference.
- Mesh sensitivity on two meshes is not mesh independence.

## 7. Next work when CFD resumes, in order

**1. Supply tee, network C1.** Nearly every real network has tees, so this decides whether the idea works for complex ductwork.
   - *Reference first.* The tee data in PR 6 are withheld for licence reasons, and C1's coefficients are invented. Find measured
     dividing-tee data that may be quoted, close to C1: area ratio 0.64, 40 % of the flow into the branch. Without it, the tee can be
     run but not judged.
   - *Ask the owner:* the hand calculation does not state the tee's branch angle or edge shape.
   - *Mesh.* The present mesh is one straight duct bent along one path, so it cannot branch. A new method is needed. Test it on the straight
     duct and the R/D = 1 elbow first: it should give K near 0.40 at Re 26 876, or the tee result cannot be trusted.
   - *Convention.* K per path on the combined-flow velocity (`K-Convention.md`, section 4). The tee's own length is still provisional
     there and needs an owner decision.
   - *Done when:* both path coefficients on at least two meshes, compared with the measured data, with limits set beforehand.

**2. Close fittings.** Two bends, or a bend and a tee, a few diameters apart. This is where tables are weak and CFD could add most.

**3. Low-flow bend.** Only if small ducts matter for the product: read Ito (1960), J. Basic Eng. 82:131-143, if the owner can get it,
and find better measurements below Re 30 000. Then a Reynolds-stress or scale-resolving run.

**4. Standard settings.** The owner has not decided on the table in `Bend-Loss-Check-PR.md`. Extend it only with fittings that were tested.

M1 (storing a duct network in SAM) is separate, now the next work, and tracked in
https://github.com/SAM-BIM/SAM_OpenFoam/issues/7.

## 8. Suggested start for the next CFD session

Only after the owner resumes CFD. New session, Plan mode first, because the tee needs a new meshing method and an agreed reference. Use a strong reasoning model at high effort.
Prompt to paste:

```text
Continue the duct CFD work in SAM-BIM/SAM_OpenFoam. Task: the supply tee, network C1.

Start in Plan mode. Show me the plan and wait for my approval before writing code or running CFD.

Read first, on branch sow/2026-Q4:
1. AGENTS.md
2. documentation/Agent-Continuity-Duct-CFD-Q4.md (the handover: findings, setup, what already failed, next work)
3. documentation/Duct-Network-Hand-Calculations.md, Network C
4. documentation/K-Convention.md, sections 3 and 4
Then check PROJECT_PROGRESS.md and the open PRs. Do not repeat what section 5 of the handover lists as failed.

Order of work:
1. Reference data. Find measured loss data for a dividing tee that we may quote, close to C1 (area ratio 0.64, 40 % of the
   flow into the branch). C1's own tee coefficients (0.04 and 0.90) are invented, so do not judge CFD against them.
   If there is no usable data, tell me before going further.
2. Meshing. The present mesh cannot branch. Propose a method, and prove it on a straight duct and on the R/D = 1
   elbow at Re 26 876 (expect K near 0.40) before using it on a tee.
3. Tee CFD. Straight-path and branch-path K on the combined-flow velocity, at least two meshes, using the proposed standard
   settings in documentation/Bend-Loss-Check-PR.md.
4. Compare with the measured data, then calculate C1 with those coefficients against CFD of the whole network.

Ask me in the plan: the tee's branch angle and edge shape, how the tee's own length is counted, and the pass limits.
Set the limits before the runs and report a miss as a miss.

Rules:
- Screening only: no result goes into the library or the solver, and nothing is tuned to match.
- Only SAM-BIM on GitHub. Use --repo SAM-BIM/SAM_OpenFoam on every gh command and check the remote URLs first.
- Do not commit licensed values (Lindab, ALNOR, Idelchik, ASHRAE).
- New branch from sow/2026-Q4, then a draft PR into sow/2026-Q4.
- Do not merge and do not edit PROJECT_PROGRESS.md.
- Leave some processor cores free and queue the runs.
- When done, update the handover file: findings, failures and next work.
```

## 9. How to keep this useful

Update this file on the PR branch when a finding changes: correct the row in section 2, add failures to section 5, and move finished work out of
section 7. Keep evidence in the PR records and link to it. After merge, `PROJECT_PROGRESS.md` gets its closeout as AGENTS.md
says, and should point here.
