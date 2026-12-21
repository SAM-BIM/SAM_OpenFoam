# PR record - pressure loss of a drawn network by CFD, compared with the hand calculations

Base: `sow/2026-Q4`. Branch: `claude/network-cfd-vs-hand-calcs`, started from `claude/fitting-cfd-feasibility`
(`cc458b75`, draft PR 10), so **it contains PR 10 and depends on it**. Tracking issue:
https://github.com/SAM-BIM/SAM_OpenFoam/issues/7. **Validated content SHA: `215cfd0f231b743c27fc2a124ffc52591cce66b1`.** A record-only commit follows.
The PR description holds the PR number, final head and hosted checks. Merge needs owner approval (AGENTS.md).
`PROJECT_PROGRESS.md` is not touched.

## Status

Draft. The chain from a drawn network to a CFD pressure loss works for networks A1 and B1 of
`documentation/Duct-Network-Hand-Calculations.md`, and every limit set before the runs was met. **Screening only:** no
coefficient here may be used in the library or the solver, and the WP1 production study stays on hold.

## Result

Total-pressure loss from the unit to the terminal:

| | A1: 6 m straight, 125 mm, 40 l/s | B1: 100 mm, bend, expansion to 125 mm, 20 l/s |
| --- | --- | --- |
| Hand calculation as published | 7.399 Pa | 5.300 Pa (bend K 0.20 is invented, so CFD should not match it) |
| Hand calculation, reference coefficients | 7.399 Pa | 5.899 Pa (bend K 0.3536 Ito, expansion K 0.1296 Borda-Carnot) |
| CFD, coarse mesh | 7.195 Pa (-2.8 %) | 6.138 Pa (+4.0 %) |
| CFD, finer mesh | **7.315 Pa (-1.1 %)** | **6.296 Pa (+6.7 %)** |

Percentages are against the hand calculation with reference coefficients.

![Total pressure along both networks](network-cfd-evidence/comparison.png)

Where the 0.40 Pa difference in B1 comes from (finer mesh):

| Part | Hand | CFD | Difference |
| --- | --- | --- | --- |
| Friction, all ducts | 4.013 Pa | 4.021 Pa | +0.01 Pa |
| Bend, from its own run | 1.380 Pa (K 0.354) | 1.711 Pa (K 0.438) | +0.33 Pa |
| Sudden expansion, from its own run | 0.506 Pa (K 0.130) | 0.618 Pa (K 0.158) | +0.11 Pa |
| Whole network minus the sum of the parts | assumed 0 | -0.05 Pa | -0.05 Pa |
| Total | 5.899 Pa | 6.296 Pa | +0.40 Pa |

- **The bend coefficient is the main difference**, not the network method. CFD is 24 % above Ito here and was 14 % to
  22 % above it in PR 10. Which of the two is right is not settled: Ito is used below its stated range (Re 20 000) and
  has not been checked against the original paper.
- **The expansion** is also higher than Borda-Carnot, which assumes flat velocity profiles; PR 10 found the same.
- **Adding the parts up works at this spacing.** The fittings change the total by only -0.05 Pa (0.9 %). Part of that is
  the terminal being 8 diameters after the expansion, where the loss is not complete. Closer fittings were not tested.
- **CFD spreads each fitting's loss over the duct after it**; the hand method books it at the fitting. The total at the
  end is comparable, a pressure read just after a fitting is not.

## Checks set before the runs

| Check | Limit | Found |
| --- | --- | --- |
| Drawing reproduces the hand calculation | 0.00001 Pa; B2 refused | met; B2 refused (fittings overlap) |
| Mass imbalance | 0.1 % | at most 0.00004 % |
| Inlet pressure drift, last 50 iterations | 0.1 % | at most 0.009 % |
| Wall y+ maximum, A1 and B1 | 1.5 | 0.90 and 1.38 coarse, 0.72 and 1.04 finer |
| Coarse to finer mesh, total loss | 3 % | A1 +1.7 %, B1 +2.6 % |
| A1 against hand | 5 % | -1.1 % |
| B1 against hand, reference coefficients | 10 % | +6.7 % |

- **The mesh is not proven fine enough.** Loss rises on refinement in both networks; in B1 that moves away from the hand
  value. Two meshes, no GCI. Nearly all of the change is in friction and in the bend.
- **B1 did not meet its residual targets** (4000 iterations coarse, 2000 finer). Its inlet pressure keeps swinging by
  0.2 % over the last 1000 iterations, about 0.02 Pa, so the drift check over 50 iterations alone would look too good.
  A1 and the two separate-fitting runs converged on both meshes.

## Work

- `python/prototypes/drawn_network.py`, `drawings/*.json`: a drawing is points with x, y, z and ducts with diameters.
  Lengths and bend angles come from the coordinates; coefficients are kept in named sets. It feeds
  `samfoam.duct_reference`, so there is still one hand-calculation engine. Prototype format, not a proposed SAM format.
- `python/prototypes/network_cfd.py`: one continuous half-model O-grid along the drawn centreline, wall-resolved
  k-omega SST. 40 diameters are added before the unit point and 10 after the terminal, and are not counted. It refuses
  tees, reducers, extract networks and bends that are not all in one plane.
- `python/prototypes/fitting_cfd.py` (from PR 10): split into reusable functions. Its case files are byte-identical before
  and after for all seven cases (105 files).
- `python/tests/test_drawn_network.py`: 15 tests; no numpy needed, so they run in CI.
- `documentation/network-cfd-evidence/`: result, checkMesh log and solver-log tail per run, comparison, plot.

No change to `samfoam`, the library, the schemas or the workflows.

## Validation (local, Windows 11, Docker Desktop, 24 cores)

```
cd python && python -m pytest -q                                                    # 269 passed
cd python/prototypes                                                                # Python with numpy and matplotlib
python network_cfd.py run A1:1:4 B1:1:6 B1-bend-alone:1:4 B1-expansion-alone:1:6 PR10-round-elbow:1:4
python network_cfd.py run A1:1.35:4 B1:1.35:8:2000:1 B1-bend-alone:1.35:5:2500:1 B1-expansion-alone:1.35:7:2500:1
python network_cfd.py compare 1 1.35
```

- Tool check: the PR 10 round elbow, meshed by the new tool, gives K_excess 0.3726 (PR 10: 0.3727) on the same cell count.
  Its y+ maximum is 1.67, as in PR 10; it is a tool check, not one of the comparison runs.
- Rerun from the validated SHA with `network_cfd.py run A1:1:6 B1:1:14:1500`: A1 7.1955 Pa (first run 7.1955), B1 6.1357 Pa
  (first run 6.1378, a difference inside the swing above). The finer runs were not repeated. The first coarse runs were
  solved before the last edits to the extraction and read again with the committed code.
- Solve time per case was 2 to 29 minutes coarse and 4 to 52 minutes finer, with the cases sharing the cores.
- The finer B1 and separate-fitting runs start from the coarse result to save iterations. The finer A1 run started from
  scratch.
- Image `opencfd/openfoam-run:2606`, the digest recorded in the PR 10 record.

## Limits and open points

- Two networks, one operating point each, smooth round ducts, standard air. No tee, so no real branching network yet.
- The CFD itself is not run by GitHub checks; numpy, matplotlib and Docker are not in CI.
- Full fields are machine-local in `runs/network_cfd/` (git-ignored).

## Next step

Owner decides whether the network comparison is accepted as a proof of concept. Then, in this order: settle the bend
difference (third mesh, second turbulence model, Ito against the original paper), and the C1 supply tee, which needs a new
meshing method. M1 (persistence prototype, SAM) is parked at the owner's request and can resume independently.
