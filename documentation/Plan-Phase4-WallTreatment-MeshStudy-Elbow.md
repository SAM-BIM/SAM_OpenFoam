# Plan: wall treatment, mesh and Re study, first fitting (90-degree elbow)

Status: **draft for independent review. Nothing in this plan is implemented.** Written 2026-12-19 on `sow/2026-Q4`
(`5f48c67a`). Reviewer: please start with "Review request" at the end.

## 1. Context a reviewer needs

SAM_OpenFoam computes local pressure-loss coefficients K of duct fittings with headless OpenFOAM (v2606, Docker,
`simpleFoam`, k-omega SST) and stores them, with provenance, in a fitting library. The library feeds a ventilation
network solver (Darcy-Weisbach plus K-values) used in a building-services learning tool. CFD never runs in the learner's
loop. Overall plan (private doc, summarised): Phase 4 is done when **CFD matches published tables for 3-5
well-documented fittings, with a mesh-independence check**; risk register says an unvalidated CFD pipeline "can produce
confident wrong numbers".

Repository: https://github.com/SAM-BIM/SAM_OpenFoam (public, LGPL-3.0-or-later). Python driver in `python/samfoam`
(standard library only); 37 unit tests on the PR #1 branch (36 on `sow/2026-Q4` until it merges).

### What is established (PR #1, head `689821ec`)
Evidence: https://github.com/SAM-BIM/SAM_OpenFoam/pull/1 , record
`documentation/StraightPipe-First-Run-PR.md`, data in `documentation/straight-pipe-evidence/mesh-0.75/`.

- Straight round pipe, D = 0.2 m, L = 60 D, U = 5 m/s, air (nu = 1.516e-5 m2/s), Re = 65 963, uniform (plug) inlet,
  `fixedValue` p at outlet, wall functions (`nutkWallFunction`), smooth wall.
- Mesh: blockMesh O-grid, 126 720 hex cells (mesh level 0.75), first-cell height set for y+ ~ 50, max non-orthogonality
  29.3, max aspect ratio 9.4.
- Pressure sampled (area-average of **static** kinematic p) on planes at 40 D and 55 D.
- Result: f_CFD = 0.018996 vs smooth Colebrook 0.019656, **-3.4 %**; converged by residualControl at iteration 333
  (about 3.5 min, one core); wall y+ 30.3 / 43.0 / 51.7 (min / mean / max).
- Hand check of the extraction from the committed sampled pressures reproduces f_CFD.

### What is NOT established
One mesh, one Re, one diameter. No mesh-independence or Re-sweep evidence. The -3.4 % is unexplained. The inlet is a plug
profile (relies on 40 D development). K extraction for fittings (total pressure, extrapolation) is not implemented or
tested in CFD. The Docker image digest was not compared with Docker Hub (rate-limited). The manual GitHub OpenFOAM
workflow has not run.

### Known constraint driving this plan
With wall functions the first cell must stay at y+ >~ 30. The current generator keeps the first-cell height for a target
y+ and refines by multiplying cell counts, so refinement eventually makes cells smaller than the target and **y+ falls
below 30** (estimated about 27 at level 1.5, about 20 at level 2; not CFD-verified). A clean mesh-independence study is
therefore not possible with the current wall treatment.

## 2. Decision to make: wall treatment

| Option | Description | For | Against |
| --- | --- | --- | --- |
| A. Wall functions, fixed wall cell | Keep first cell at y+ ~ 40-60; refine core, axial and growth only | cheap (1e5-1e6 cells); matches current results; mesh study isolates core/axial error | friction and separation depend on the wall model, which is not refined away; weak for bends with separation |
| B. Low-Re wall-resolved | y+ <= 1, about 25-35 cells in the boundary layer, growth <= 1.2 | wall model error decreases with refinement; better for separation after bends/tees | ~5-10x cells; needs parallel runs; SST stiffer to converge |
| C. Both | A for fast screening, B for library values | pragmatic | two paths to maintain and validate |

Rough sizing for B (my estimate, not run): u_tau = U sqrt(f/8) = 0.248 m/s, first-cell centre y = nu/u_tau = 6.1e-5 m
(first cell height about 1.2e-4 m); span 0.06 m with growth 1.15 needs about 31 cells; with 16 core cells and 8 axial
cells/D over 60 D that is roughly 1 million cells. Run time scaling from the measured 126k-cell case suggests
tens of minutes to about an hour on one core; **unmeasured**.

**Proposed decision: B for library values, A kept only as a documented screening mode.** Reason: fittings separate, and
a K that depends on a wall function is hard to defend. B must first be shown to reproduce straight-pipe friction.

## 3. Work packages (each its own PR into `sow/2026-Q4`, evidence committed, final CI green)

### WP1 - Straight-pipe study (decides the wall treatment)
1. Add a low-Re mesh mode to the generator (first-cell height from target y+, geometric growth, same O-grid). Keep the
   wall-function mode.
2. Run three systematically refined meshes per mode with a constant refinement ratio r >= 1.3 (cells scale about r^3 in
   3D; refine radial and axial together). Report f on each, Richardson extrapolation and Grid Convergence Index
   (Roache, safety factor 1.25 for three grids), observed order p, and asymptotic-range check.
3. Re sweep at the finest affordable mesh: Re = 3e4, 6.6e4 (current), 1e5, 2e5, 3e5 by changing U at fixed D
   (U about 2.3-23 m/s; Mach < 0.07, incompressible assumption holds). Compare with smooth Colebrook and Blasius
   or Haaland where applicable; also compare the mean velocity profile in wall units with the log law.
4. Check pressure-gradient linearity: use more than two planes (for example 30, 35, 40, 45, 50, 55 D) and fit, instead of
   a single pair, so developing-flow effects are visible.
5. Wire `cores > 1` (`decomposePar`, scotch, `mpirun`, `reconstructPar` or `-parallel` post-processing).

Gate G1 (proposed): finest low-Re |f_CFD / f_Colebrook - 1| <= 3 % across the Re sweep, GCI_fine on f <= 2 %,
observed order within a plausible range, y+ <= 1.5 everywhere, residuals and plane-gradient drift converged. If the
-3.4 % persists under refinement, record it as model bias and carry it as an uncertainty on K rather than hiding it.

### WP2 - Developed inlet
Fittings need fully developed upstream flow without paying 40 D of pipe in every case. Options: (i) periodic precursor
pipe with `meanVelocityForce` writing inlet U, k, omega profiles, mapped to the fitting inlet (mapped patch or
`timeVaryingMappedFixedValue`); (ii) a fixed 20-30 D development length; (iii) analytical profile (power law) with
turbulence from correlations. Proposed: (i), verified by f in the periodic pipe matching WP1 and by the fitting-inlet
profile matching the precursor.

Gate G2: inlet profile of U, k, omega matches the precursor to a stated tolerance; straight pipe with mapped inlet and
only 10 D reproduces the WP1 pressure gradient.

### WP3 - K extraction machinery
- Sample **total** pressure, mass-flux weighted (weight by phi), on many planes upstream and downstream of the fitting.
  Static p area-average is correct only for constant area and uniform flow; it is not what the plan's definition uses.
  The exact v2606 function-object syntax for total pressure with flux weighting is **not yet verified**.
- Linear fits of the fully developed total-pressure gradient upstream and downstream, extrapolated to the fitting
  reference plane(s); K = (jump at the fitting - friction of the equivalent straight length) / (0.5 rho U_ref^2), with
  `physics.loss_coefficient` as the existing helper. The convention for the reference plane and the friction
  subtraction must be fixed and documented (see review question 4).
- Test the machinery first on the straight pipe (K must be 0 within noise) and on a sudden contraction or expansion
  (Borda-Carnot gives K analytically), before any bend.

Gate G3: K(straight pipe) = 0 within the plane-fit uncertainty; sudden expansion K within a few percent of
Borda-Carnot, or the deviation explained.

### WP4 - 90-degree round elbow, r/D = 1
- Geometry: constant-diameter round elbow, centreline bend radius r = D, 10 D upstream, 40 D downstream (proposed;
  recovery length to be justified from the WP3 gradient fits, not assumed).
- Mesh: structured blockMesh sweep with arc edges, O-grid cross-section, same low-Re boundary layer as WP1.
  Alternative: gmsh -> STL -> snappyHexMesh with layers (the original stack proposal); snappy is likely needed only for
  tees and non-trivial fittings. Decision requested in review question 5.
- Study: three meshes (GCI on K), Re = 1e5, 2e5 and one higher value, because K varies with Re.
- Compare with published values from primary sources (Idelchik handbook; ASHRAE duct fitting data; CIBSE Guide C) read
  by a person from the licensed copy. **No table values are copied into this repository until redistribution licensing is
  checked** (open risk in `PROJECT_PROGRESS.md`). Published sources disagree with each other by a margin that must set
  the acceptance band; the band is requested in review question 6.

Gate G4: K_CFD within the agreed band of the published range at each Re, GCI on K reported, inlet and mesh settings
recorded in the case manifest.

### WP5 (later, not planned in detail)
Tee with flow split, reducer, library JSON schema and C# reader, manual workflow on GitHub runners, licensing review.

## 4. Process and reproducibility rules
- Branch per work package, owner-reviewed PR into `sow/2026-Q4`; `PROJECT_PROGRESS.md` only after merge (AGENTS.md).
- Record in each PR: tested SHA, exact commands, image digest, mesh counts, y+ range, residual and drift criteria,
  PASS / FAIL / NOT RUN. A passing unit test is not CFD evidence.
- Pin the image by digest, not only by tag. The current default tag `opencfd/openfoam-run:2606` exists; Docker Hub
  rate-limited the verification, so the digest used so far came from a mirror.
- Each result must be reproducible from the committed case manifest; generated cases stay out of git.

## 5. Risks
- Cost: wall-resolved meshes need parallel runs. A laptop may need hours per elbow case; unmeasured.
- Low-Re SST convergence: may need relaxation changes, `bounded` schemes or a potentialFoam-initialised start.
- Steady RANS may not converge for bends (unsteady separation); a transient or hybrid check may be needed.
- Model bias: k-omega SST is known to be imperfect for secondary flow in bends; a spread against published K may be
  model error, not mesh error. The plan separates the two via GCI, not by tuning.
- Published K sources disagree, so "match the tables" has no single target.
- Licensing of reference tables limits what can be committed or redistributed.
- Environment: the first run used a mirror image pull; CI uses Docker Hub and may hit rate limits.

## 6. Out of scope here
Tees and reducers, library schema, C# integration, GUI, transient LES, heat transfer, roughness, non-circular ducts
(rectangular ducts come later through hydraulic diameter, which is only an approximation).

## 7. Review request

Please review as an engineer who will have to trust the resulting K-values. Challenge the plan, do not polish the wording.
For each finding give: severity (blocks / should fix / nit), the plan section, and the evidence or source.

Specific questions:
1. Is B (low-Re, y+ <= 1) the right default for library values, or is A sufficient for bends at duct Reynolds numbers
   (about 3e4-3e5)? Is there a better intermediate (for example SST with automatic wall treatment at y+ 1-30)?
2. Are the WP1 gate numbers sensible (3 % on f, GCI <= 2 %, y+ <= 1.5)? What does the literature say about SST friction
   bias in smooth pipes at these Re, and is the observed -3.4 % consistent with it?
3. Is the GCI procedure (three grids, r >= 1.3, 3D scaling, safety factor 1.25) applied correctly when axial and radial
   refinement are tied together and the mesh is a blockMesh O-grid?
4. K definition: which convention should be used for the reference plane and for subtracting friction (ASHRAE duct
   fitting database vs Idelchik vs CIBSE), and does the extrapolation-of-gradients method match how those tables were
   measured? What upstream and downstream lengths are required for a 90-degree elbow at these Re?
5. blockMesh sweep vs snappyHexMesh for the validation fittings: which gives better-controlled boundary layers for the
   elbow, and when does snappy become necessary?
6. What acceptance band is defensible for the elbow given the spread between published sources? Which 3-5 fittings give
   the best validation coverage (suggest an order after the elbow)?
7. Is a steady RANS result trustworthy for a 90-degree bend, or should WP4 include a transient or different-model check?
8. Is the developed-inlet approach in WP2 (periodic precursor with `meanVelocityForce`) sound for k-omega SST, and is
   mapping k and omega from the precursor adequate?
9. Anything a CFD specialist or a ventilation designer would find missing, wrong, or over-scoped for a first validated
   fitting? Any claim above that you cannot support or that contradicts the OpenFOAM v2606 documentation?

Items marked unmeasured or unverified (run times, y+ at level 1.5 and 2, total-pressure function-object syntax, Docker
Hub digest) are known gaps, not findings.
