# Reference selection criteria for CFD validation

How a published reference is chosen before any CFD result exists (Phase 4 plan, WP0; plan section 6 fixes the
acceptance bands). The choice is made once per fitting, recorded with reasons, and not changed after results are seen.

## 1. Criteria

| # | Criterion | Requirement |
| --- | --- | --- |
| C1 | Geometry match | Same fitting class and shape; for WP3: smooth round constant-area 90-degree bend, centreline R/D = 1 |
| C2 | Convention stated | Gross or excess, reference velocity, reference planes stated, or enough detail to convert to K_excess (`documentation/K-Convention.md`) |
| C3 | Reynolds coverage | Data at Re about 26 876 (WP3 point), or a documented Re correction reaching it; coverage down to about 7 000 preferred for later work |
| C4 | Inlet condition | Fully developed upstream flow, or the condition stated |
| C5 | Uncertainty | Stated uncertainty, scatter or underlying measurements identifiable |
| C6 | Traceability | Edition, table or diagram, page; primary source preferred to a compilation that copies it |
| C7a | Validation-use permission | The licence or terms allow using the values to validate CFD results (reading, comparing, reporting the comparison) |
| C7b | Redistribution permission | Whether the values may be committed to this repository or shipped in the library; recorded, not required |

C1, C2, C3 and **C7a are required**. Among candidates that meet them, prefer the best C5 and C6. C7b decides only
where the values may live: without it, the comparison is reported but the source's values stay out of the repository
and out of the library stores (store records need `redistribution = permitted`).

## 2. Process

1. A person with the licensed copy reads each candidate and fills the record below. Values are not committed unless
   C7b allows it.
2. Convert the candidate's value to K_excess at the WP3 point with the f and L_eq stated in the record.
3. Choose one reference per fitting by the rules in section 1 and record the reasons, including why the others were
   not chosen.
4. Freeze the choice in a PR before any CFD result for that fitting exists. Later changes need a stated reason and a
   new review.

## 3. Candidates to assess for WP3 (90-degree round bend, R/D = 1)

Not yet assessed: whether each meets C1-C7b has to be read from the licensed copy.

| Source | To check |
| --- | --- |
| Idelchik, Handbook of Hydraulic Resistance (edition to record) | bend diagram for smooth round bends, its convention, Re correction range, inlet condition |
| ASHRAE duct fitting data (ASHRAE Handbook - Fundamentals, Duct Design, and the Duct Fitting Database; edition to record) | round smooth-radius elbow entry, reference velocity, Re basis, licensing of database values |
| CIBSE Guide C (edition to record) | round bend data, convention, Re basis |

The sudden expansion (WP2) is checked against the analytical Borda-Carnot value K = (1 - A1/A2)^2 on the upstream
velocity; a measured reference is optional and, if used, goes through the same criteria.

## 4. Record template

```text
Fitting:                90-degree round bend, R/D = 1, smooth, constant area
Source:                 title, edition, table or diagram, page
C1 geometry:            match / differences
C2 convention:          gross or excess; reference velocity; reference planes; conversion needed
C3 Re coverage:         range; correction used to reach Re = 26 876
C4 inlet:               stated condition
C5 uncertainty:         stated value or scatter
C6 traceability:        primary or compiled; original data source
C7a validation use:     permitted? (required)
C7b redistribution:     commit/ship allowed? (recorded)
Value at WP3 point:     K_source (not committed unless C7b allows), conversion, K_excess
Decision:               chosen / not chosen, reasons
Recorded by, date:
```

## 5. Status
No reference has been selected. Selection needs the licensed copies and is an owner action; the result is
recorded in this document (without restricted values) before WP3.
