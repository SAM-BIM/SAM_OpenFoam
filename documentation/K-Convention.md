# K convention for the network solver, fitting library and CFD

Normative. Applies to every local-loss coefficient that the network solver uses, the fitting library stores, or the
CFD pipeline produces. Decided in the Phase 4 plan (PR #2, merged `bf704a68`). Implemented by `samfoam.library` and
tested in `python/tests/test_library.py`.

**Library K is excess K. Friction is counted exactly once: by the network solver, over the full centreline length,
fittings included.**

## 1. Definitions

| Symbol | Meaning |
| --- | --- |
| U_ref | Reference bulk velocity of the stated section (section 4), from the actual volume flow |
| q_ref | Reference dynamic pressure, rho U_ref^2 / 2 (Pa); in OpenFOAM kinematic form U_ref^2 / 2 (m2/s2) |
| p_t | Total pressure, p + rho U^2 / 2; OpenFOAM `simpleFoam` p is kinematic (p/rho), so p_t = p + U^2/2 there |
| D | Reference diameter (hydraulic diameter for non-circular ducts) of the reference section |
| L_eq | Equivalent straight length of the fitting: its centreline length, the same length the network solver counts |
| f | Darcy friction factor used for the L_eq conversion; its basis is recorded (`friction_basis`): the CFD case's own measured value for CFD records, the source's or Colebrook for published data |
| K_gross | Total-pressure loss between the fitting's reference planes, over q_ref, friction of the fitting's own length included |
| K_excess | K_gross - f L_eq / D: the loss caused by the fitting beyond straight-duct friction. **The library coefficient.** |

All quantities SI. rho cancels in K; it appears only when a pressure is reported in Pa, and is then stated.

## 2. Rules

1. **Network solver.** For each path: dp = sum over segments of f (L / D) q + sum over fittings of K_excess q_ref,
   with L measured node to node **along the centreline, through the fittings**. No fitting length is left out of L,
   and no friction is added inside K.
2. **CFD.** Fit the fully developed total-pressure lines upstream and downstream of the fitting, extrapolate them to
   the fitting's tangent planes (inlet and outlet faces of the fitting) and take the jump: that is K_gross q_ref. The
   extrapolation removes the friction of the straight pipes either side. Then K_excess = K_gross - f L_eq / D, with
   L_eq as in section 3 and **f the case's own measured developed-flow friction factor** (from the fitted upstream
   gradient; `friction_basis = cfd_measured`), so that the CFD's friction error is not carried into K. Agreement
   of that f with Colebrook is a separate physical check (WP1 gate), not part of K. Pressure is total, mass-flux
   weighted, kinematic. (This refines the plan's "f(Re) smooth Colebrook" for CFD records, after review of PR #3.)
3. **Published sources.** Classify each source before use: gross or excess, reference velocity, reference planes, Re
   basis. Convert to K_excess with the f and L_eq recorded in the record's `source_conversion`. ASHRAE, Idelchik and
   CIBSE are not assumed to share a convention.
4. **Records.** A record stores K_excess (design value) and, where known, K_gross (traceability), with
   `friction_factor` and `leq_over_d` such that K_excess = K_gross - f L_eq / D holds to 1e-6
   (`samfoam.library.CONVERSION_TOL`).
5. **Applicability.** A record is one scalar at one operating point. Its `validity` is where that scalar applies:
   geometry parameters and flow ratio are single points (min = max = the record's value); a Reynolds range is
   allowed only with `reynolds_justification` (why K does not depend on Re over it). A formula or source curve the
   scalar came from may be documented in `formula` with its own wider range; it **never** widens the scalar's
   applicability. Outside the applicability, `samfoam.library.check_use` returns findings that the caller shows
   to the user; nothing is extrapolated silently. Example: the Borda-Carnot record K = 0.1296 applies at area
   ratio 0.64 only, although the formula holds for 0-1 (at 0.25 it would give 0.5625).
6. **Fitting rules.** Required geometry parameters, their physical domains, the reference velocity (section 4) and
   L_eq (section 3) per fitting type are enforced by `samfoam.library.FITTING_RULES`. Numbers must be finite.
   K_excess may be negative where that is physical (for example a tee's straight path).
7. **Use.** The network solver and course use only the active approved records
   (`samfoam.library.load_active_approved`): state `approved`, one per id; superseded records are kept for
   traceability and are not used.

## 3. Equivalent length per fitting type

| Fitting | L_eq / D | Status |
| --- | --- | --- |
| Straight segment (regression only) | L / D (`length_over_d`) | fixed, enforced |
| Bend, angle theta, centreline radius R | theta (rad) R / D; 90-degree, R/D = 1: pi/2 | fixed, enforced |
| Sudden expansion, sudden contraction, terminal | 0 (tangent planes coincide) | fixed, enforced |
| Reducer (conical) | axial length / D of the reference section | provisional (enforced as `length_over_d`): fixed with the first reducer record |
| Tee, per path | centreline length from the combined-duct plane to the path's outlet plane | provisional, not enforced: fixed with the first tee record |

## 4. Reference velocity per fitting type

| Fitting | U_ref |
| --- | --- |
| Bend, reducer | bulk velocity of the stated section (`section_bulk`); reducers state which side |
| Sudden expansion | upstream bulk velocity (`upstream_bulk`) |
| Sudden contraction | downstream bulk velocity (`downstream_bulk`) |
| Dividing and combining tees | **combined-flow** duct velocity (`combined_flow`), K per path (straight, branch), as a function of flow ratio and area ratio (owner approved) |

A source on another reference velocity is converted; K scales with (U_source / U_ref)^2, and the conversion is
documented in `source_conversion` (owner approved).

## 5. Regression cases (two distinct cases)

At the MVP upper operating point, D = 0.125 m, U = 3.2595 m/s (40 l/s), air nu = 1.516e-5 m2/s: Re = 26 876, smooth
Colebrook f = 0.02410, q = 5.312 m2/s2 kinematic (6.40 Pa at rho = 1.204 kg/m3).

1. **Coincident reference planes** (zero-length "fitting" in a straight pipe): dp = 0, so **K_gross = K_excess = 0**.
2. **Finite straight segment** of length L between its two end planes, treated as a fitting: dp = f (L/D) q, so
   **K_gross = f L / D** and, with L_eq = L, **K_excess = 0**. For L = 1 m: K_gross = 0.02410 x 8 = 0.1928,
   K_excess = 0. The network solver gives the same dp for "1 m of duct" and for "1 m of duct + this fitting".

In library and solver tests both cases hold exactly (`test_regression_coincident_reference_planes`,
`test_regression_finite_straight_segment`).

In CFD two different questions are asked of a straight pipe, and they are kept apart:
- **Extraction verification:** with the case's own measured f, a finite segment gives K_gross = f_CFD L/D and
  K_excess = 0 within the fit uncertainty, and coincident planes give 0. This tests the extraction machinery (WP2).
- **Physical agreement:** f_CFD against Colebrook (WP1 gate, <= 3 %). Using Colebrook f in the extraction check
  would mix the two: K_excess would become (f_CFD - f_Colebrook) L/D. Example: PR #1's 15 D segment gives
  f_CFD 3.4 % below Colebrook; with Colebrook f that would read as K_excess = -0.0099, which is a physical
  disagreement, not an extraction error.

## 6. Why the convention matters at MVP Reynolds numbers

The friction of a 90-degree R/D = 1 bend's own length, f pi/2, is the difference between K_gross and K_excess:

| Point | Re | f | f pi/2 |
| --- | --- | --- | --- |
| 125 mm main, 40 l/s | 26 876 | 0.0241 | 0.038 |
| 100 mm branch, about 8 l/s | about 6 700 | 0.0344 | 0.054 |

Using a gross value as if it were excess counts this friction twice; using an excess value where the network omits
the fitting length counts it zero times. Either error is comparable to the +/-0.02 absolute part of the elbow
acceptance band.

## 7. Known limitations of schema version 1
- One record holds one operating point; a coefficient over a range of Re or flow ratio is a set of records. Tables or
  fitted functions come in a later minor or major schema version.
- L_eq for reducers and tees is provisional (section 3).
