# Plan: wall treatment, mesh study, K convention and first fittings

Status: **draft, revision 2 (after review 1). Nothing in this plan is implemented.** Base `sow/2026-Q4` (`5f48c67a`).
Revision 1 was `02bd6c4c`. Review 1 and how each finding was handled: section 8.

## 1. Context

SAM_OpenFoam computes local pressure-loss coefficients K of duct fittings with headless OpenFOAM (v2606, Docker,
`simpleFoam`, k-omega SST) and stores them, with provenance, in a fitting library. The library feeds a ventilation
network solver (Darcy-Weisbach plus K-values) in a building-services learning tool; CFD never runs in the learner's
loop. Phase 4 of the overall plan is done when **CFD matches published tables for 3-5 well-documented fittings, with a
mesh-independence check.** The main risk is a numerically converged K whose physical definition differs from the
published reference.

Repository: https://github.com/SAM-BIM/SAM_OpenFoam (public, LGPL-3.0-or-later). Python driver in `python/samfoam`
(standard library only); 37 unit tests on the PR #1 branch (36 on `sow/2026-Q4` until it merges).

### Established (PR #1, head `689821ec`; record `documentation/StraightPipe-First-Run-PR.md`)
- Straight round pipe, D = 0.2 m, L = 60 D, U = 5 m/s, air (nu = 1.516e-5 m2/s), Re = 65 963, plug inlet, smooth wall,
  wall functions (`kqRWallFunction`, `omegaWallFunction`, `nutkWallFunction`).
- blockMesh O-grid, 126 720 hex cells; wall y+ 30.3 / 43.0 / 51.7 (min / mean / max).
- Schemes: `div(phi,U)` bounded linearUpwind; `div(phi,k)` and `div(phi,omega)` **bounded first-order upwind**.
- Area-average of **static** kinematic p on planes at 40 D and 55 D: f_CFD = 0.018996 vs smooth Colebrook 0.019656,
  **-3.4 %**; converged by residualControl at iteration 333 (about 3.5 min, one core). Hand check reproduces f_CFD.
- Sampled plane area 0.031214 m2 vs exact 0.031416 m2: the polygonal cross-section is **0.64 % small**.

### Not established
One mesh, one Re. The -3.4 % is unexplained and is **not** attributed to the turbulence model: inlet development,
discretisation, polygonal geometry and wall treatment are not yet separated. No K extraction exists in CFD. Docker Hub
digest unverified (rate-limited; a mirror digest was used). The manual GitHub OpenFOAM workflow has not run.

## 2. Decision: wall treatment

**B, wall-resolved SST (y+ <= 1), for library values. A, wall functions, kept for screening and regression only.**
Review 1 agreed. Automatic (y+-insensitive) wall treatment is deferred: a third mode would add validation work now.

A study with a fixed wall cell (A) is reported as a **sensitivity study**, never as mesh independence.

## 3. K convention (fixed before any extraction is written)

Two quantities are stored for every fitting result:

- **Gross loss** K_gross: fully developed upstream and downstream total-pressure lines, fitted in their developed
  regions, extrapolated to the fitting's **tangent planes** (inlet and outlet faces of the fitting); jump between them
  divided by the reference dynamic pressure.
- **Excess loss** K_excess = K_gross - f_ref * L_eq / D, where L_eq is the fitting's equivalent straight length
  (centreline length). For a 90-degree elbow with R/D = 1, L_eq / D = pi/2, so K_excess = K_gross - f pi/2; at
  Re = 1e5 (smooth Colebrook f = 0.01799) the difference is **0.0283**, not negligible against an elbow K.

No friction is subtracted twice: extrapolation to the tangent planes already removes the upstream and downstream pipe
friction; only the fitting's own length is subtracted, and only for K_excess. `physics.loss_coefficient` stays the
helper for K_excess; a K_gross helper is added.

Recorded with every K: reference velocity (bulk velocity of the stated section from the CFD mass flow, not the nominal
input), pressure convention, reference planes, L_eq and f_ref used, fit windows, Re.

Pressure: OpenFOAM `simpleFoam` p is **kinematic** (p/rho, m2/s2). Total kinematic pressure p_t = p + |U|^2/2, and K is
formed with the kinematic dynamic pressure U_ref^2/2; rho never enters. Physical Pa appear only in reports, with rho
stated.

Each published reference is classified as gross or excess (and its reference velocity and planes) before comparison.
ASHRAE, Idelchik and CIBSE are **not** assumed to share a convention.

## 4. Work packages (each its own PR into `sow/2026-Q4`, evidence committed, final CI green)

### WP0 - references and acceptance criteria (documentation only, before any fitting result)
- Select the comparison reference for the 90-degree R/D = 1 elbow and for the sudden expansion; record each source's
  convention (section 3), Re range and stated uncertainty. Values are read by a person from the licensed copy and are
  **not committed** until redistribution licensing is checked.
- Fix the acceptance band now (section 5), so success is not defined by the closest published value after the fact.

### WP1a - wall-resolved feasibility (one Re, three meshes)
1. Low-Re mode in the generator. Wall boundary conditions (to be confirmed against the v2606 sources, then
   regression-tested per mode): k `fixedValue` ~0; omega `omegaWallFunction` in its viscous-sublayer limit (or the
   v2606-documented low-Re equivalent); nut `nutLowReWallFunction` or `fixedValue 0`. Wall-function mode keeps
   today's set. A unit test asserts the generated wall BCs of each mode.
2. Coarse mesh designed to meet the wall requirement (y+ <= 1) itself; finer meshes refine **all** directions
   (axial, circumferential, radial core and wall-normal, including first-cell height) by a constant ratio r >= 1.3.
   Record actual cell counts, h = (V/N)^(1/3), achieved ratios and the wall-normal distribution.
3. Track per mesh: actual cross-section area, wetted perimeter, hydraulic diameter, bulk velocity from mass flow.
   f is evaluated with the actual bulk velocity and states which diameter it uses.
4. More sampling planes (30-55 D) with a linear fit, so development effects are visible.
5. Iterative uncertainty: residual and plane-gradient drift small against the mesh-to-mesh change; mass imbalance
   inlet/outlet recorded.
6. Celik et al. (2008) procedure: observed order, convergence type (monotonic / oscillatory / divergent), GCI_fine with
   Fs = 1.25. Richardson extrapolation is not reported where the asymptotic-range check fails.

Gate G1a: section 5 thresholds. If missed, the cause is investigated before WP1b; the -3.4 % is decomposed, not labelled.

### WP1b - sensitivity and range (only after G1a)
- Scheme sensitivity on the fine mesh: `div(phi,k)` and `div(phi,omega)` linearUpwind vs upwind.
- Re sweep: 3e4, 6.6e4, 1e5, 2e5, 3e5 (U about 2.3-23 m/s at D = 0.2 m; Mach < 0.07).
- Parallel runs (`cores > 1`: decomposePar, scotch, mpirun, reconstruct), needed for the elbow.

### WP2 - developed inlet
Periodic precursor pipe with `meanVelocityForce`; U, k, omega mapped consistently to the fitting inlet. Verify mass flow,
U, k, omega profiles against the precursor, and that a straight pipe with mapped inlet and 10 D length holds the WP1a
pressure gradient. Document how the precursor pressure gradient is recovered from the imposed forcing.

### WP3 - extraction machinery and sudden expansion
- Total kinematic pressure, mass-flux weighted, on many planes. Flux weighting on a **cutting plane is not assumed**
  to behave like a mesh faceZone: verify against an independent integration (for example faceZone planes in the
  blockMesh topology, or a hand integration of sampled U and p) before use.
- Straight pipe: K_gross = 0 within the fit uncertainty.
- **Sudden expansion** (not contraction, which needs a contraction coefficient): compare with Borda-Carnot,
  K = (1 - A1/A2)^2 on the upstream velocity, including recovery-length and fit-window sensitivity.

Gate G3: straight pipe K within noise; sudden expansion within its section 5 band, or the deviation explained.

### WP4 - 90-degree round elbow, R/D = 1
- Structured blockMesh sweep (O-grid section, arc edges), same wall-resolved layer as WP1a; snappyHexMesh only when
  branching or complex geometry needs it.
- 10 D upstream (mapped inlet), 40 D downstream; one representative case rerun at 60 D downstream, and fit windows
  varied, before any K is accepted.
- Three meshes, GCI on K <= 5 %. Monitor K, secondary velocity and separation, not only residuals; persistent
  oscillation triggers a transient check.
- One representative condition rerun with a transient solve or another turbulence model (model sensitivity).
- Re: 1e5, 2e5 and one higher value.

Gate G4: K_gross and K_excess reported; the convention-matched one meets the WP0 band; numerical, model and reference
uncertainty reported separately.

### WP5 (later)
Order after the elbow: long-radius elbow R/D = 2, conical reducer, dividing tee; then library schema, C# reader,
manual workflow on GitHub runners, licensing review.

## 5. Acceptance gates (provisional engineering criteria, fixed before results)

| Metric | Gate |
| --- | ---: |
| Straight-pipe f vs smooth Colebrook (wall-resolved, fine mesh) | <= 3 % |
| Fine-grid GCI on f | <= 2 % |
| Wall-resolved y+ | target <= 1; max <= 1.5, exceptions documented |
| Mass-flow imbalance inlet/outlet | <= 0.1 % |
| Final pressure-gradient drift | <= 0.1 % |
| Fine-grid GCI on elbow K | <= 5 % |
| K vs preselected convention-matched reference | within +/-10 % or +/-0.02 absolute, whichever is larger (absolute value proposed, to confirm in WP0 against the reference's own uncertainty) |

The straight-pipe percentage error is **not** transferred to elbow K uncertainty.

## 6. Reproducibility and process
- Branch per work package; owner-reviewed PR; `PROJECT_PROGRESS.md` only after merge (AGENTS.md).
- Each PR records tested SHA, commands, image digest, mesh counts and ratios, geometry metrics, y+ range, iterative
  criteria, PASS / FAIL / NOT RUN. A passing unit test is not CFD evidence.
- Image pinned by digest. Generated cases stay out of git; each result reproducible from its committed manifest.

## 7. Risks
- Cost: wall-resolved straight pipe about 1 million cells by estimate (unmeasured); elbows need parallel runs.
- Low-Re SST convergence may need relaxation or initialisation changes.
- Steady RANS may not settle for bends; transient check planned in WP4.
- SST is imperfect for secondary flow; model sensitivity is reported, not tuned away.
- Published sources disagree and use different conventions; WP0 fixes one reference per fitting in advance.
- Licensing of reference tables limits what can be committed.
- CI pulls from Docker Hub and may hit rate limits.

## 8. Review log

### Review 1 - GPT, 2026-12-19, on revision 1 (`02bd6c4c`)
Supplied by the owner. Verdict: request changes on B1-B3. Claims checked against the repository before acting: wall BCs
(`straight_pipe.py`), first-order k/omega schemes, plane area 0.031214 m2 (-0.64 %), f pi/2 = 0.0283 at Re = 1e5 - all
confirmed. The reviewer ran the 37 unit tests and reproduced f_CFD from committed data; did not rerun OpenFOAM.

| Finding | Disposition |
| --- | --- |
| B1 K convention, possible double friction subtraction | Accepted: section 3; gross and excess stored; WP0 classifies references |
| B2 mesh study must refine all directions; fixed wall cell is not mesh independence | Accepted: WP1a items 2 and 6; section 2 |
| B3 low-Re turbulence wall BCs unspecified | Accepted: WP1a item 1, with per-mode regression test; exact v2606 BCs still to confirm |
| S1 do not call -3.4 % SST bias yet | Accepted: section 1 and G1a |
| S2 scheme sensitivity (upwind k/omega) | Accepted: WP1b |
| S3 verify mapped inlet | Accepted: WP2 |
| S4 kinematic vs physical pressure | Accepted: section 3 |
| S5 flux weighting on cutting planes | Accepted: WP3, independent check |
| S6 sudden expansion, not contraction | Accepted: WP3 |
| S7 downstream recovery and fit-window sensitivity | Accepted: WP4 (60 D rerun) |
| S8 model or transient sensitivity | Accepted: WP4 |
| S9 criteria and reference before results | Accepted: WP0, section 5 |
| Geometry: plane area 0.64 % small | Accepted: WP1a item 3 |
| Smaller feasibility stage first | Accepted: WP1a split from WP1b |

## 9. Open points for the next review
1. Exact v2606 low-Re wall BCs for k, omega and nut (WP1a item 1).
2. The absolute K tolerance (+/-0.02 proposed) and the choice of reference per fitting (WP0).
3. Whether a faceZone-based plane is the better default for flux-weighted total pressure (WP3).
