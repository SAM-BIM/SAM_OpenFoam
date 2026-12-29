# Plan: shared K convention, fitting library contract, and the first CFD milestone

Status: **revision 4, approved by independent review 3 as a planning document; owner merge pending. Nothing in this
plan is implemented.** Base `sow/2026-Q4`. Revisions: 1 `02bd6c4c`, 2 `486677e5`, 3 `ed1a76a5`. Review findings and
how each was handled: section 10.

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

### MVP building and flow regime (owner decision, 2026-12-19)
85 m2 single-storey two-bedroom apartment, seven spaces, balanced MVHR at **40 l/s per side**, circular rigid ducts
**125 mm (mains) and 100 mm (branches)**. Owner-calculated operating Re about **6 700-26 900** (air, nu = 1.516e-5 m2/s):

| Point | Duct | Flow | U | Re | smooth f | f pi/2 |
| --- | --- | --- | --- | --- | --- | --- |
| Upper: full flow in a main | 125 mm | 40 l/s | 3.2595 m/s | 26 876 | 0.0241 | 0.038 |
| Lower: smallest terminal branch | 100 mm | about 8 l/s | about 1.02 m/s | about 6 700 | about 0.034 | about 0.053 |

Consistency note: 40 l/s through a 100 mm duct would be Re 33 600, above the stated range, so 100 mm carries branch
flows only. At these Re the friction of a bend's own length (f pi/2 = 0.037-0.053) is large against a typical elbow
K, so the convention in section 2 is decisive. Re about 7 000 is turbulent but close to the low end of fully
turbulent pipe data; Re dependence of K is strongest here.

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
  and combining tees: K per path (straight and branch), referenced to the **combined-flow** duct velocity (owner
  approved), as a function of flow ratio and area ratio, with L_eq per path. A source on another reference is
  converted, and the conversion is documented in the record (owner approved).
- **Pressure:** OpenFOAM p is kinematic (p/rho); p_t = p + |U|^2/2; K formed with U_ref^2/2. Pa only in reports, with
  rho stated. SI throughout.
- **Regression checks (two distinct cases):**
  - *Coincident reference planes* (zero-length "fitting" in a straight pipe): K_gross = K_excess = 0.
  - *Finite straight segment* of length L treated as a fitting between its two end planes: K_gross = f L / D and
    K_excess = 0. The network solver gives the same pressure drop for "duct" and for "duct + this fitting".
  In CFD both hold within the fit uncertainty; in the library and solver tests they hold exactly.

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
Deliverables (implementation of WP0 starts only after this plan is merged):
- `documentation/K-Convention.md`: section 2 as the normative definition, with both regression cases worked.
- Versioned JSON Schema for library records (section 3), example records for the generated and approved stores, and
  unit tests: schema validation, rejection of invalid records, generated/approved separation, and the two regression
  cases computed with `physics` helpers.
- Reference-selection criteria, applied to choose the WP3 elbow reference and the sudden-expansion reference:
  geometry match (smooth round constant-area 90-degree bend, R/D = 1); stated convention (gross / excess, reference
  velocity, planes) or enough detail to convert; data at or a documented Re correction down to Re about 2.7e4 (and
  ideally 7 000); stated uncertainty or scatter; licensing that allows the intended use. Candidates: Idelchik
  handbook, ASHRAE duct fitting data, CIBSE Guide C. The choice is recorded with reasons; values are read by a person
  from the licensed copy and not committed until licensing is checked.
- Acceptance bands (section 6) fixed before any result.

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
6. One case at the MVP upper operating point: **D = 0.125 m, U = 3.2595 m/s, Re about 26 876** (owner decision).
   Smooth Colebrook f = 0.0241; first cell for y+ = 1 at the cell centre about 1.7e-4 m (u_tau about 0.179 m/s).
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
- **One Re**: the selected reference's Re nearest 26 876 (D = 0.125 m), or 26 876 itself if the reference covers it.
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
| Elbow K_excess vs convention-matched reference | +/-10 % or +/-0.02 absolute, whichever is larger (owner approved, provisional) |

Added by owner acceptance in review 2 of PR #4 (WP1), applied to every mesh study:
- a Richardson value or GCI acceptance needs mesh validation to pass, monotonic convergence and an observed order p
  within 0.5-3;
- the largest final iterative drift must be below 10 % of the smallest relative mesh-to-mesh change of the quantity.

The straight-pipe percentage error is not transferred to elbow uncertainty. Numerical, model and reference uncertainty
are reported separately.

## 7. After M1 (planned only once M1 passes and run times are measured)
- Re coverage **7 000-30 000** (MVP operating range 6 700-26 900 with margin) for the elbow and later fittings, at
  D = 0.100 m and 0.125 m; scheme sensitivity (k/omega linearUpwind vs upwind); parallel runs.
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
- Low MVP Re (7 000-30 000): fewer published data, stronger Re dependence of K, and Re about 7 000 close to the
  lower limit of fully turbulent data and of the turbulence model's comfort range.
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

Added by the author in revision 3 (not from the reviews): MVP Re regime assumption, superseded in revision 4 by the
owner's building data.

### Review 3 - GPT, 2026-12-19, final review of revision 3 (`ed1a76a5`)
Supplied by the owner. Verdict: approved to merge as a planning document, with one clarification. Owner decisions
given with it are recorded as such.

| Item | Disposition |
| --- | --- |
| Distinguish coincident-plane regression (K_gross = K_excess = 0) from finite segment (K_gross = fL/D, K_excess = 0) | Accepted: section 2, WP0 |
| Combined-flow reference velocity for tees | Owner approved: section 2 |
| Documented source conversions | Owner approved: section 2 |
| Elbow acceptance +/-10 % or +/-0.02, whichever is larger | Owner approved (provisional): section 6 |
| MVP building: 85 m2 apartment, 40 l/s per side, 100/125 mm ducts, Re 6 700-26 900 | Owner decision: section 1 |
| WP1 at D = 0.125 m, U = 3.2595 m/s, Re about 26 876 | Owner decision: WP1 item 6 |
| WP3 reference: closest appropriate published source | WP0 criteria |
| Later coverage Re 7 000-30 000 | Section 7 |

## 11. Open points
1. Exact v2606 low-Re wall BCs (WP1 item 1), confirmed from the v2606 sources before WP1.
2. Which published source meets the WP0 criteria for the elbow at Re about 2.7e4, and its licensing.
