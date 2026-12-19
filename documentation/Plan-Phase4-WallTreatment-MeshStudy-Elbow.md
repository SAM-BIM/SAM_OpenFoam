# Plan: shared K convention, fitting library contract, and the first CFD milestone

Status: **draft, revision 3 (after reviews 1 and 2). Nothing in this plan is implemented.** Base `sow/2026-Q4`.
Revisions: 1 `02bd6c4c`, 2 `486677e5`. Review findings and how each was handled: section 10.

## 1. Context

SAM_OpenFoam computes local pressure-loss coefficients K of duct fittings with headless OpenFOAM (v2606, Docker,
`simpleFoam`, k-omega SST). The coefficients go into a fitting library that a ventilation network solver uses
(Darcy-Weisbach friction plus K local losses, index run, balancing) in the Building Services Learning Tool MVP: one
guided course to design and balance an MVHR system for a small building (one floor, 6-8 rooms). The MVP plan defines
local loss as **K with the equivalent straight-duct friction removed**, every K citing its source and valid range,
out-of-range use flagged and never silently extrapolated. **CFD never runs in the interactive learner workflow.**

Repository: https://github.com/SAM-BIM/SAM_OpenFoam (public, LGPL-3.0-or-later). Python driver `python/samfoam`.

### Established (PR #1, merged `ba7faf40`; record `documentation/StraightPipe-First-Run-PR.md`)
- Straight round pipe, D = 0.2 m, U = 5 m/s, Re = 65 963, plug inlet, wall functions (`kqRWallFunction`,
  `omegaWallFunction`, `nutkWallFunction`), k and omega convection first-order upwind, 126 720 hex cells.
- f_CFD 0.018996 vs smooth Colebrook 0.019656 (**-3.4 %**), converged at iteration 333 (about 3.5 min, one core),
  wall y+ 30-52. Sampled cross-section 0.64 % smaller in area than the exact circle (polygonal mesh).
- One mesh, one Re; the -3.4 % is unexplained and not attributed to the turbulence model.

### MVP flow regime (assumption until the MVP building is chosen)
Small MVHR ductwork is typically about 100-160 mm diameter at about 2-4 m/s, so **Re is about 1.3e4-4.5e4**, below
the first run's 6.6e4. At these Re smooth Colebrook f is 0.021-0.029 and, for a 90-degree R/D = 1 bend, the friction
of the fitting's own length (f pi/2) is **0.034-0.045** of dynamic pressure: the convention in section 2 matters more
here than at Re 1e5. CFD Re ranges below are set from this regime and are re-set once the building's duct sizes and
flows exist.

## 2. Shared K convention (one definition for network solver, library and CFD)

**Library K is excess K.** Friction is counted exactly once, by the network solver, over the full centreline length.

- **Network solver:** each path's friction is f (L / D) rho v^2 / 2 with L measured **node to node along the duct
  centreline, through the fittings**; each fitting adds K_excess rho v_ref^2 / 2. No fitting length is left out of L
  and none is counted twice.
- **Library:** stores K_excess as the coefficient used for design, plus the data needed to convert it (section 3).
- **CFD:** K_gross from fully developed upstream and downstream **total-pressure** lines extrapolated to the fitting's
  tangent planes (this removes the friction of the straight pipes upstream and downstream);
  K_excess = K_gross - f(Re) L_eq / D, with L_eq the same centreline length the network solver uses (90-degree elbow,
  R/D = 1: L_eq / D = pi/2). f(Re) is the smooth (or stated-roughness) Colebrook value at the case Re, recorded.
  K_gross is kept for traceability only.
- **Published sources:** each is classified (gross or excess, reference velocity, reference planes, Re basis) before
  use. A gross source is converted to excess with the f and L_eq recorded; ASHRAE, Idelchik and CIBSE are not
  assumed to share a convention.
- **Reference velocity:** stated per fitting type. Bends and reducers: the stated section's bulk velocity. Dividing
  and combining tees: K per path (straight and branch), referenced to the **combined-flow** duct velocity, as a
  function of flow ratio and area ratio, with L_eq per path. If a source uses another reference, the conversion is
  recorded.
- **Pressure:** OpenFOAM p is kinematic (p/rho); p_t = p + |U|^2/2; K formed with U_ref^2/2. Pa only in reports, with
  rho stated. SI throughout.
- **Regression check:** a straight duct segment modelled as "duct + fitting with K_excess = 0" gives the same pressure
  drop as the duct alone; a CFD straight pipe gives K_gross = K_excess = 0 within the fit uncertainty.

## 3. Fitting library data contract (brought forward: delivered before any fitting result)

A versioned JSON Schema in this repository; one record per coefficient (or coefficient table/function).

| Field group | Content |
| --- | --- |
| Identity | id, schema version, fitting type, record version |
| Geometry | dimensionless parameters (R/D, area ratio, angle, branch diameter ratio), shape (round / rectangular), reference dimension |
| Flow condition | Re basis and value(s), flow ratio for tees, inlet condition (developed / stated) |
| Coefficient | K_excess value, table or fitted function over the parameters; path for tees; K_gross where known |
| Convention | excess; reference velocity and section; reference planes; L_eq / D; f used for conversion; pressure = total |
| Validity range | ranges of every parameter and Re; outside the range the solver flags the use, never extrapolates silently |
| Provenance | source type (published table / CFD / hand calculation / manufacturer); citation; for CFD: case manifest, commit SHA, image digest, mesh level, solver settings |
| Licensing | redistribution status (permitted / restricted / unknown), licence text or reference; restricted values are not committed |
| Uncertainty | numerical (GCI), model sensitivity, reference uncertainty, each separately; combined value only with its method stated |
| Validation status | generated / under review / approved / rejected / superseded; reviewer, date, evidence link |

**Generated and approved coefficients are separate stores.** CFD writes only to the generated store. A coefficient
moves to the approved store only through an owner-reviewed PR that meets its gate. The network solver and the course
read only the approved store.

**CFD stays outside the learner loop:** a fitting with no approved coefficient is flagged to the learner (with the
nearest approved alternatives, if any) and logged as a request; CFD runs offline; its result enters the generated store
and becomes usable only after approval. This replaces "CFD computes one when a learner needs it" in the MVP plan.

## 4. Decision: wall treatment

**Wall-resolved SST (y+ <= 1) for library values; wall functions kept for screening and regression only.** A study with
a fixed wall cell is reported as a sensitivity study, never as mesh independence. Automatic wall treatment deferred.

## 5. Milestone M1 (the first CFD milestone, deliberately small)

M1 = **verified straight pipe + validated extraction machinery + one independently validated 90-degree elbow.**
Re sweeps and further fittings come only after M1, using measured run times.

### WP0 - convention, contract, references, criteria (documentation and schema only)
- Write section 2 as `documentation/K-Convention.md` and the JSON Schema with one example record per store; schema
  validation unit test.
- Select the convention-matched reference for the R/D = 1 elbow and for the sudden expansion; record its convention,
  Re basis and uncertainty. Values read by a person from the licensed copy; not committed until licensing is checked.
- Fix the acceptance band (section 6) before any result.

### WP1 - straight pipe, wall-resolved, one Re, three meshes (verification)
1. Low-Re generator mode. Wall BCs confirmed against the v2606 sources, then a unit test per mode: k `fixedValue` ~0;
   omega `omegaWallFunction` in its viscous-sublayer limit or the v2606-documented low-Re equivalent; nut
   `nutLowReWallFunction` or `fixedValue 0`. Wall-function mode keeps today's set.
2. Coarse mesh already meets y+ <= 1; finer meshes refine **all** directions (axial, circumferential, core, wall-normal
   including first-cell height) by a constant ratio r >= 1.3; record cell counts, h = (V/N)^(1/3), achieved ratios and
   wall-normal distribution.
3. Track area, wetted perimeter, hydraulic diameter and bulk velocity from mass flow per mesh; f uses the actual bulk
   velocity and states its diameter.
4. Sampling planes 30-55 D with a linear fit; iterative error small against mesh-to-mesh change; mass imbalance
   recorded.
5. Celik et al. (2008): observed order, convergence type, GCI_fine (Fs = 1.25); no Richardson value outside the
   asymptotic range.
6. One Re inside the MVP regime (proposed Re = 3e4 at D = 0.2 m, U about 2.3 m/s, until the building fixes it).
7. Measure wall time and cells per run: the input to every later cost estimate.

### WP2 - extraction machinery (validation)
- Developed inlet: periodic precursor with `meanVelocityForce`; U, k, omega mapped consistently; mass flow, profiles and
  the pressure gradient of a 10 D mapped-inlet pipe checked against WP1; how the precursor gradient follows from the
  forcing documented.
- Total kinematic pressure, mass-flux weighted, on many planes; flux weighting on a cutting plane verified against an
  independent integration (faceZone planes or hand integration of sampled U and p) before use.
- Straight pipe: K_gross = 0 within fit uncertainty.
- Sudden expansion vs Borda-Carnot, K = (1 - A1/A2)^2 on the upstream velocity, with recovery-length and fit-window
  sensitivity.

### WP3 - one 90-degree round elbow, R/D = 1 (independent validation)
- Structured blockMesh sweep (O-grid, arc edges), wall-resolved layer as WP1.
- 10 D upstream (mapped inlet), 40 D downstream; one rerun at 60 D downstream and varied fit windows before K is
  accepted.
- Three meshes, GCI on K; K, secondary velocity and separation monitored; persistent oscillation triggers a transient
  check; one model or transient sensitivity run.
- **One Re**, the reference's Re nearest the MVP regime.
- K_excess compared with the preselected reference; result enters the **generated** store; approval is a separate
  owner decision with an independent review.

## 6. M1 gates (provisional, fixed before results)

| Metric | Gate |
| --- | ---: |
| Straight-pipe f vs smooth Colebrook (wall-resolved, fine mesh) | <= 3 % |
| Fine-grid GCI on f | <= 2 % |
| Wall-resolved y+ | target <= 1; max <= 1.5, exceptions documented |
| Mass-flow imbalance | <= 0.1 % |
| Final pressure-gradient drift | <= 0.1 % |
| Straight pipe K_gross | 0 within fit uncertainty |
| Sudden expansion K vs Borda-Carnot | band set in WP0 |
| Fine-grid GCI on elbow K | <= 5 % |
| Elbow K_excess vs convention-matched reference | +/-10 % or +/-0.02 absolute, whichever is larger (absolute value to confirm in WP0) |

The straight-pipe percentage error is not transferred to elbow uncertainty. Numerical, model and reference uncertainty
are reported separately.

## 7. After M1 (planned only once M1 passes and run times are measured)
- Re sweep across the MVP regime for the elbow; scheme sensitivity (k/omega linearUpwind vs upwind); parallel runs.
- Further fittings **taken from the MVP building's fitting list** (MVP next action), expected to include dividing
  tees (supply) and combining tees (extract), reducers and bends of other R/D. Published tables first; CFD only where a
  fitting is not covered or the reference is restricted. Terminals and valves normally use manufacturer data.
- Manual workflow on GitHub runners; image pinned by digest.

## 8. Process and reproducibility
- Branch per work package, owner-reviewed PR into `sow/2026-Q4`; `PROJECT_PROGRESS.md` only after merge (AGENTS.md).
- Each PR records tested SHA, commands, image digest, mesh counts and ratios, geometry metrics, y+, iterative criteria,
  PASS / FAIL / NOT RUN. A passing unit test is not CFD evidence. Generated cases stay out of git.

## 9. Risks
- Cost of wall-resolved meshes unmeasured (straight pipe about 1 million cells by estimate); WP1 measures it.
- Low-Re SST convergence; steady RANS may not settle in the bend (transient check in WP3).
- SST error in secondary flow: reported as model sensitivity, not tuned away.
- Published sources disagree and differ in convention; WP0 fixes one reference per fitting in advance.
- Low MVP Re: fewer published data, stronger Re dependence of K.
- Licensing limits what can be committed or shipped.
- The network solver is not in this repository: section 2 must be adopted by whichever repository implements it.
- Docker Hub rate limits in CI.

## 10. Review log

### Review 1 - GPT, 2026-12-19, on revision 1 (`02bd6c4c`)
Supplied by the owner; claims checked against the repository (wall BCs, first-order k/omega, plane area -0.64 %,
f pi/2 = 0.0283 at Re 1e5): all confirmed.

| Finding | Disposition |
| --- | --- |
| B1 K convention, possible double friction subtraction | Accepted: section 2 |
| B2 refine all directions; fixed wall cell is not mesh independence | Accepted: WP1 items 2 and 5; section 4 |
| B3 low-Re wall BCs unspecified | Accepted: WP1 item 1; exact v2606 BCs still to confirm |
| S1 do not call -3.4 % SST bias | Accepted: section 1 |
| S2 scheme sensitivity | Accepted: section 7 (after M1) |
| S3 verify mapped inlet | Accepted: WP2 |
| S4 kinematic vs physical pressure | Accepted: section 2 |
| S5 flux weighting on cutting planes | Accepted: WP2 |
| S6 sudden expansion, not contraction | Accepted: WP2 |
| S7 recovery and fit-window sensitivity | Accepted: WP3 |
| S8 model or transient sensitivity | Accepted: WP3 |
| S9 criteria and reference before results | Accepted: WP0, section 6 |
| Plane area 0.64 % small | Accepted: WP1 item 3 |
| Smaller feasibility stage | Accepted: section 5 |

### Review 2 - GPT, 2026-12-19, on revision 2 (`486677e5`) against the full MVP plan
Supplied by the owner as direction for revision 3.

| Finding | Disposition |
| --- | --- |
| Keep wall-resolved SST and structured elbow mesh | Kept: sections 4, 5 |
| Shared K convention across solver, library, CFD; excess K; friction once | Accepted: section 2 |
| Library data contract early, generated separate from approved | Accepted: section 3, WP0 |
| M1 = straight pipe, extraction, one validated elbow | Accepted: section 5; Re sweep moved to section 7 |
| Later fittings from the MVP building, incl. dividing and combining tees | Accepted: section 7 |
| CFD outside the learner workflow | Accepted: section 3 (offline request, approval before use) |
| Preserve review 1 blocking findings | Kept: WP1, WP2, section 2 |

Added by the author in revision 3 (not from the reviews): MVP Re regime assumption (section 1) and the choice of
WP1 and WP3 Re from it.

## 11. Open points for the next review
1. Exact v2606 low-Re wall BCs (WP1 item 1).
2. Absolute K tolerance (+/-0.02 proposed) and the reference per fitting (WP0).
3. Tee reference velocity: combined-flow velocity proposed; confirm against the selected sources.
4. Whether the MVP building's duct sizes confirm the Re regime in section 1.
