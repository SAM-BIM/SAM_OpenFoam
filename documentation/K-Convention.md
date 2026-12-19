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
| f | Darcy friction factor; smooth-pipe Colebrook at the record Re unless a roughness is stated |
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
   f at the case Re (recorded) and L_eq as in section 3. Pressure is total, mass-flux weighted, kinematic.
3. **Published sources.** Classify each source before use: gross or excess, reference velocity, reference planes, Re
   basis. Convert to K_excess with the f and L_eq recorded in the record's `source_conversion`. ASHRAE, Idelchik and
   CIBSE are not assumed to share a convention.
4. **Records.** A record stores K_excess (design value) and, where known, K_gross (traceability), with
   `friction_factor` and `leq_over_d` such that K_excess = K_gross - f L_eq / D holds to 1e-6
   (`samfoam.library.CONVERSION_TOL`).
5. **Validity.** A coefficient is used only inside its validity range (Re, geometry parameters, flow ratio). Outside
   it, `samfoam.library.check_use` returns findings that the caller shows to the user; nothing is extrapolated
   silently.

## 3. Equivalent length per fitting type

| Fitting | L_eq / D | Status |
| --- | --- | --- |
| Straight segment (regression only) | L / D | fixed |
| Bend, angle theta (rad), centreline radius R | theta R / D; 90-degree, R/D = 1: pi/2 | fixed |
| Sudden expansion, sudden contraction | 0 (tangent planes coincide) | fixed |
| Reducer (conical) | axial length / D of the reference section | provisional: fixed with the first reducer record |
| Tee, per path | centreline length from the combined-duct plane to the path's outlet plane | provisional: fixed with the first tee record |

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
`test_regression_finite_straight_segment`); in CFD they must hold within the fit uncertainty.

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
