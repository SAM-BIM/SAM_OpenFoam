# PR record - why the CFD loss of the round bend is above Ito

Base: `sow/2026-Q4`. Branch: `claude/bend-loss-check`, started from `claude/network-cfd-vs-hand-calcs` (`8b5ca713`, draft
PR 11), so **it contains draft PRs 10 and 11 and depends on both**. Tracking issue:
https://github.com/SAM-BIM/SAM_OpenFoam/issues/7. **Validated content SHA: `a817afd0fdf06e4b64c4f984cf9b9e88d459eead`.** A record-only
commit follows. The PR description holds the PR number, final head and hosted checks. Merge needs owner approval
(AGENTS.md). `PROJECT_PROGRESS.md` is not touched.

## Status

Draft. **Screening only:** no coefficient here may be used in the library or the solver. Nothing was tuned to match.

## Answer

Round 90 degree bend, R/D = 1, smooth. K is the total-pressure loss coefficient without the friction of the bend's own length
(`K_excess` in `documentation/K-Convention.md`).

1. **The mesh is not the cause.** A third mesh raises K further; it does not bring it back to Ito.
2. **Part of the gap is Ito's formula.** At Re 100 000 it gives 0.266, 11 % below Ito's own measured point at this radius
   (0.298). CFD on the second mesh gives 0.301.
3. **The rest grows as the flow falls and is not explained.** All three turbulence models tested are above the formula. All three
   are of the same family (eddy viscosity), so an error they share is not excluded.

![Bend loss against Reynolds number](bend-loss-evidence/bend.png)

| Re | Ito's formula | CFD k-omega SST, mesh 1 / 1.35 / 1.82 | Above the formula, finest | Measured |
| --- | --- | --- | --- | --- |
| 16 797 | 0.357 (below its stated range) | 0.411 / 0.438 / - | 23 % | none found |
| 26 876 | 0.330 | 0.373 / 0.400 / 0.409 | 24 % | 0.316 at Re 33 000 (Eindhoven) |
| 50 000 | 0.299 | 0.335 / 0.346 / - | 16 % | 0.318 and 0.324 at Re 42 000 and 56 000 (Eindhoven) |
| 100 000 | 0.266 | 0.298 / 0.301 / - | 13 % | 0.298 (Ito's point), 0.291 at Re 101 000 (Eindhoven) |

The Eindhoven values are about 20 % uncertain, so they neither confirm nor reject the CFD at low flow.

Other turbulence models, K on mesh 1 / 1.35:

| Re | k-omega SST | LaunderSharmaKE | kEpsilonPhitF (v2-f type) |
| --- | --- | --- | --- |
| 16 797 | 0.411 / 0.438 | 0.438 / - | 0.429 / - |
| 26 876 | 0.373 / 0.400 | 0.424 / 0.436 | 0.415 / 0.426 |
| 100 000 | 0.298 / 0.301 | 0.302 / - | 0.330 / - |

A Reynolds-stress model (EBRSM) was tried three times with different starting fields, the last from the SST result. It diverged each
time and is not offered by the tool.

**Mesh error at Re 26 876.** The three meshes (131 544, 318 240 and 790 020 cells) show an apparent order of 3.7, more than the
schemes can deliver, so it is not used. With order 2 the limit is 0.419 and the grid convergence index 3.3 %; with order 1,
which the first-order turbulence convection may justify, 0.434 and 7.8 %. The other flows have two meshes only.

## References, and what was not read

- **Ito (1960) original: not read** (paywalled). The formula, and the range R/r 2.01 to 14.60 of the bends, are as quoted by
  Crawford, Cunningham and Spence (2007). The dataset in draft PR 6 copies Crawford's equations correctly.
- **Ito's measured point** is read from the vector marks of Crawford's Fig. 11b: equivalent length 18.13 D at R/r = 2.01, Re 1e5.
  Crawford plots its own bends (R/r 1.3, 5 and 20) together with Ito's data, so this point can only be Ito's. That is an
  inference. It is one point at one flow; it does not show how far off the formula is elsewhere.
- **Eindhoven:** van Druenen et al. (2022), CLIMA, CC-BY 4.0, dataset `tue2022.elbow90.r1d.d200` in draft PR 6. Values there
  still include the friction of the bend's own length; it is taken off here. Galvanised, 11 D downstream only.
- That paper reports its own SST runs 32 % above its measurements on average. Here SST is about 3 to 8 % above the same
  measurements at Re 50 000 to 100 000. The difference between the two CFD studies is not explained.
- Tawackolian and Kriegel (2022, TU Berlin) tested 15 models on rectangular bends: most get the change with Reynolds number
  wrong below 2e5. For their main bend most curves were too flat, the opposite of the trend against Ito's formula here.

## Meaning for the network comparison (draft PR 11)

The bend adds about 0.3 Pa to the 6.3 Pa of network B1. That conclusion stands. "CFD is 24 % above Ito" should now be read as:
partly the formula, partly an unsettled difference at low flow.

## Proposed standard settings (for the owner to decide, not adopted)

What these runs support for smooth round ducts, scaled from diameter and flow:

| Setting | Proposal | Basis |
| --- | --- | --- |
| Turbulence model | k-omega SST, resolved to the wall | Nearest to the measured points of the three tested |
| Wall cell | y+ maximum below 1.5 | Met on the second mesh in every run (1.26 or less) |
| Mesh | Second level (1.35) for results, first level only to start from | First level is 1 to 9 % below the finest, worst at low flow |
| Straight duct | 40 D before, 45 D after the last fitting | PR 10; Crawford saw disturbances up to 70 D, so K may miss a little |
| Convergence | Residuals p 5e-6, U and turbulence 1e-6; mass 0.1 %; inlet pressure drift 0.1 % | All runs here met them |
| Result | Flux-weighted total pressure, own-length friction removed with the CFD's own friction factor | K convention |
| Uncertainty note | Always: mesh change, and distance to the nearest measured case | Up to 24 % above the formula here |

Not covered: tees, reducers, bends in more than one plane (no meshing method yet), rough ducts, and dampers or other fittings
with separation at sharp edges, where these settings are untested.

## Work

- `python/prototypes/network_cfd.py`: turbulence model option (`<case>+<model>`), start from the SST result on the same mesh,
  `bend` command (mesh trend, measurements, chart).
- `python/prototypes/drawings/elbow-Re50000.json` and `elbow-Re100000.json`: the PR 10 elbow at higher flow.
- `documentation/bend-loss-evidence/`: result and log extract per run, `bend.json`, `bend.png`.

No change to `samfoam`, the library, the schemas or the workflows.

## Validation (local, Windows 11, Docker Desktop, 24 cores)

```
cd python && python -m pytest -q                       # 269 passed
cd python/prototypes                                   # Python with numpy and matplotlib
python network_cfd.py run PR10-round-elbow:1:4 B1-bend-alone:1:4 elbow-Re50000:1:5 elbow-Re100000:1:5
python network_cfd.py run PR10-round-elbow:1.35:8:3000:1 B1-bend-alone:1.35:5:2500:1
python network_cfd.py run elbow-Re50000:1.35:14:3000:1 && python network_cfd.py run elbow-Re100000:1.35:6:3000:1
python network_cfd.py run PR10-round-elbow:1.8225:14:2500:1.35
python network_cfd.py run "PR10-round-elbow+LaunderSharmaKE:1:6:3000:1"      # likewise the other model cases
python network_cfd.py bend
```

- All 17 runs met their residual targets. Mass imbalance at most 0.00002 %, inlet pressure drift at most 0.004 %.
- Wall y+ maximum: up to 1.69 on mesh 1 (above the 1.5 limit), at most 1.26 on mesh 1.35, 0.93 on mesh 1.82.
- checkMesh reports one failed check, high aspect ratio, in the Re 50 000 and 100 000 cases: very thin wall cells along long
  straight duct. Skewness and non-orthogonality are fine.
- `elbow-Re50000` on mesh 1 was repeated from the committed code: 0.3350 again. The other runs were solved while the tool was being
  edited; the edits did not touch the mesh or the SST settings.

## Next step

Start from the handover guide, `documentation/Agent-Continuity-Duct-CFD-Q4.md`.

Owner decides whether this is enough to go on. Recommended order: the C1 supply tee, compared with measured tee data; reading Ito's
original paper if the owner can get it; and a Reynolds-stress or scale-resolving run only if low-flow bends matter for the product.
