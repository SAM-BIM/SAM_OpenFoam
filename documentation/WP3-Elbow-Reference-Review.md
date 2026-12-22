# WP3 elbow reference: literature review (provisional)

Status: **provisional research record. No reference is selected or frozen.** This review prepares the owner's
selection under `documentation/Reference-Selection-Criteria.md` (criteria C1-C7b) for Phase 4 WP3
(`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`). It does not change the acceptance criteria, the plan,
the K convention or the fitting library. It commits no restricted coefficients and starts no CFD.

Target fitting: smooth circular 90-degree bend, centreline R/D = 1, D = 0.125 m, Re = 26 876, fully developed
upstream flow, library K = K_excess (`documentation/K-Convention.md`). Later coverage: Re about 7 000-30 000.

## 1. Evidence classes

The authoring session (2026-12-20) could reach only search results and a few open code repositories. Its network
blocked the publisher and repository hosts (ASME, SAGE, NIST, QUB Pure, CORE, OATAO, NTRS, Taylor & Francis), so the
authoring session read **no source in full**. Each claim carries one tag:

| Tag | Meaning |
| --- | --- |
| [B] | Bibliographic data or abstract, confirmed in search results by the authoring session |
| [S] | Stated by an open secondary source (the `fluids` Python library, MIT; the Modelica Standard Library transcription of Idelchik, BSD-3; forum posts; search-result excerpts). Not checked against the original |
| [R] | Reported by an **independent review (GPT, supplied by the owner) that read the full QUB accepted manuscript of Crawford et al. (2007)**. Not verified by the authoring session |
| [U] | Unverified: to be confirmed from the original or the licensed copy |

No row below is verified against a primary source by the authoring session. Where [R] reports what Crawford et al.
say about Ito (1960), that is Crawford's account of Ito, not Ito itself.

## 2. Comparative assessment against C1-C7b

| Candidate | Type | C1 geometry | C2 convention | C3 Re | C4 inlet | C5 uncertainty | C6 traceability | C7a / C7b |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Ito (1960)**, J. Basic Eng. 82(1):131-140, doi 10.1115/1.3662501 [B] | Primary experiment, smooth circular bends [B] | Experimental R/r 2.01-14.60, i.e. **R/D 1.005-7.30** (Crawford's account) [R]; earlier secondary range R/a 2-15 [S]. Which bend angle the R/D = 1.005 bend had: [U] | "Total loss of the bend", taken after the downstream transition region [S]; probably gross (includes friction of the bend length) [U]; convert with f pi/2 | 2x10^4-4x10^5 [S]: covers 26 876, not 7 000-20 000 | [U] | [U] | Primary | ASME copyright; C7a for owner to confirm; C7b not permitted [U] |
| **Idelchik**, *Handbook of Hydraulic Resistance*, diagram 6-1 (3rd ed. p. 357 [S]) | Compilation | Circular bends, R0/D0 0.5-3 [S]; includes R/D = 1 | zeta = zeta_loc + zeta_fr [S]; zeta_loc natively excess **if** zeta_fr = lambda L/D [U] | High-Re zeta_loc times a Re factor k_Re; transcribed form for R0/D0 > 0.7 over about 4x10^4-3x10^5 [S]; **lower Re limit decides C3** [U] | [U] (developed or uniform) | None (compilation) | Compiled; original sources to identify | Publisher copyright; C7a for owner to confirm; C7b no |
| **Crawford, Cunningham & Spence (2007)**, Proc IMechE E, doi 10.1243/0954408JPME84 [B] | Experiment + composite correlation | Own bends R/r = 1.3, 5 and 20, i.e. **R/D = 0.65, 2.5, 10: no R/D = 1** [R] | [U] | Composite method stated for 4x10^3-3x10^5 [S] | 140 D upstream [R] | Composite method within about -4/+6 % of existing data [S] | Composite method **incorporates Ito's equation** [R], so **not an independent reference** | SAGE copyright; accepted manuscript open in QUB Pure [B], licence [U] |
| ASHRAE Handbook ch. 21 / Duct Fitting Database | Compilation, licensed product | CD3-1 appears to be a die-stamped r/D = 1.5 elbow [S]; smooth round r/D = 1 entry unconfirmed [U] | Duct lengths to fitting centrelines, so Co excess-compatible [S]; not explicitly stated | [U] | [U] | ASHRAE 1941-TRP (start 2027 or later) to re-measure r/D = 1.5 elbows [B] | Compiled; may derive from Idelchik [U], so not independent of it | Paid product; redistribution restricted (MVP plan) |
| CIBSE Guide C (2007), section 4.11 (Koch) | Compilation | Circular bends; r/d = 1 "appreciably higher" loss [S] | [U] | [U] | [U] | Koch reports contradictory source data [S] | Compiled | CIBSE copyright |
| Miller, *Internal Flow Systems*, 2nd ed. (1990), ch. 9 | Compilation | r/D 0.5-10 [S] | K "includes the surface friction of the pipe as if it was straight", i.e. gross [S] | Re correction from 10^4 [S]; 7 000 not covered | Outlet-length correction C_o [S] | None | Compiled, smooth and rough data [S] | Copyright |
| ESDU 83037 | Compilation | [U] | Static-pressure-based coefficient [S] | [U] | [U] | [U] | Compiled | Subscription |
| Crane TP-410 | Compilation | r/d = 1: K = 20 f_T [S]; commercial steel, not smooth | Includes bend-length friction [S] (gross) | Fully turbulent f_T, no Re dependence [S] | n/a | None | Compiled | Copyright. **Excluded: fails C1 (roughness basis) and C3** |
| Beij (1938), NBS RP1110, J. Res. NBS 21 [B] | Primary experiment | Nine 4-inch steel bends, radii 6-80 in [B]: R/D about 1.5-20, **no R/D = 1** | Excess over straight-pipe friction [S] | [U] | [U] | [U] | Primary | US government work, likely public domain [U]. Context only: fails C1 |
| Hofmann (1929), Mitt. Hydraul. Inst. TH Muenchen; ASME translation 1935 [B] | Primary experiment, smooth and rough | [U] | [U] | [U] | [U] | [U] | Primary, old | [U] |
| Ward Smith (1963), J. R. Aeronaut. Soc. 67:437 [B] | Review and correlation | Smooth circular bends [B] | Downstream tangent and tap position explain much of the scatter in earlier data [B] | Re included [B] | n/a | n/a | Compiled | Method guidance only |
| Science and Technology for the Built Environment (2026), doi 10.1080/23744731.2026.2613624 [B] | Primary experiment, "initial results" | 90-degree bends, R/w 0.5, 1, 2 [B]; possibly rectangular [U] | [U] | Re dependence studied [B] | [U] | [U] | Primary | Publisher; open access [U] |
| Rahmeyer ASHRAE RP-968; RP-1682 (close-coupled 5-gore elbows, 305 mm) [B] | Experiments | Commercial weld or gored elbows, not smooth R/D = 1 | [U] | [U] | [U] | [U] | Primary | ASHRAE. Context only |
| CFD/LES: Ayala & Cimbala (2021), R/D = 1, Re 5 000-120 000, k-epsilon [B]; Ruetten, Schroeder & Meinke (2005), LES, Re about 2.7x10^4, curvature ratio 0.5 (R_c/D = 1 if the ratio is a/R_c) [S] | Numerical | Match | - | Match | Recycled developed inflow (Ruetten) [S] | - | - | **Not a reference** (criteria need measured or published reference data); at most a secondary-flow code-to-code check |
| Zenodo record 20917487 (25 mm PVC fittings, Re 8 000-48 000) [S] | Experiment | Commercial PVC elbow, R/D not stated | [U] | Partial | [U] | [U] | - | Licence [U]. Fails C1 |

No openly licensed primary data set meeting C1 at R/D = 1 was found.

## 3. Provisional recommendation (not a selection)

To be confirmed or rejected by the owner from the original and licensed copies; the choice is frozen only in a later
owner-reviewed PR, before any WP3 CFD result exists (criteria section 2).

- **Primary candidate: Ito (1960).** The only candidate that is a primary smooth-wall circular-bend measurement
  covering Re 26 876. Crawford's account of its experimental range (R/D down to 1.005 [R]) strengthens it. It defines
  the loss after downstream recovery, consistent with WP3's extrapolation of developed total-pressure lines to the
  tangent planes. Open conditions: (a) from the original, that the R/D = 1.005 bend was a 90-degree bend and was
  measured at Re near 26 876; (b) Ito's friction convention (gross or excess) and the f to convert with; (c) the inlet
  condition; (d) stated uncertainty or scatter.
- **Independent secondary candidate: Idelchik diagram 6-1** (zeta_loc times k_Re). A different source lineage whose
  local coefficient is natively excess-type. Open conditions: (a) k_Re reaches Re 26 876 without extrapolation;
  (b) the diagram's sources do not include Ito (check its reference list); (c) the inlet condition.
- **Crawford et al. (2007): not a fully independent reference** (its composite method incorporates Ito's equation
  [R], and its own bends do not include R/D = 1 [R]). Kept as methodological evidence (section 4) and as a possible
  low-Re trend check for the later Re sweep.
- **No fallback independent secondary is currently identified** if Idelchik fails its conditions. Candidates to read
  then: CIBSE Guide C and ESDU 83037 (both compilations; independence from Ito and Idelchik to establish).
- **Not chosen:** ASHRAE (r/D = 1 entry unconfirmed, probably Idelchik-derived, restricted); CIBSE and Miller
  (compilations, convention or Re basis unclear); ESDU (inaccessible); Crane (rough, no Re dependence); Beij (no
  R/D = 1); CFD/LES (not reference data).

## 4. Engineering points for the selection record

- **Convention size.** The bend's own friction, f pi/2, is 0.038 at Re 26 876 (smooth Colebrook f = 0.0241). That is
  larger than the +/-0.02 absolute part of the elbow band, so a gross/excess mix-up alone can decide WP3.
- **Reynolds correction.** At Re 26 876 the Re correction is a large part of both candidates' values. Indicative values
  were computed in the authoring session from the open secondary transcriptions; they are **not committed** here,
  because they derive from restricted sources (C7b) and are not reference values. The transcribed Idelchik correction
  does not return to unity at Re = 2x10^5, so the transcription must not be relied on; read the original.
- **Pressure recovery (methodological evidence, not a criteria change).** Crawford et al. used 140 D upstream and
  110 D downstream, with pressure measurements extending to 90 D downstream of the bend [R]. Ward Smith (1963) [B]
  attributes much of the scatter in earlier bend data to the downstream tangent and tap position. WP3 plans 40 D
  downstream with one rerun at 60 D and varied fit windows before K is accepted. Open question for WP3 planning: does
  40-60 D give a fully developed downstream total-pressure line at R/D = 1 and Re 26 876, and which downstream window
  did the chosen reference use? The reference's K should be compared only with a CFD K extracted over a comparable
  recovered window. No change to the plan or gates is made here.
- **Fluid.** Water against air at equal Re is acceptable (incompressible; Mach about 0.01 at 3.26 m/s). Smooth walls
  on both sides.
- **Re 7 000-20 000.** No verified primary data. Ito starts at 2x10^4 [S]; Miller's correction at 10^4 [S]. Reassess
  before the Re sweep; it does not block WP3.

## 5. Licensing considerations

- C7a (use of values to validate and report the comparison) is required and is **not determined here** for any
  source. The owner records it per source from the licence or terms of the copy used.
- C7b (commit or ship values): no candidate's coefficients are committed. ASME, Begell/CRC (Idelchik), ASHRAE, CIBSE,
  IMechE/SAGE, Crane and ESDU material is treated as restricted until shown otherwise.
- The QUB accepted manuscript of Crawford et al. is openly accessible; its reuse licence is unknown.
- Beij (1938) is a US government publication and may be public domain; unconfirmed, and it fails C1 anyway.
- The `fluids` (MIT) and Modelica (BSD-3) code is open, but their coefficients transcribe restricted sources, so they
  do not make those values redistributable.

## 6. Documents to obtain

Essential:
1. Ito, H. (1960), J. Basic Eng. 82(1):131-140, doi 10.1115/1.3662501 (ASME); Crawford et al. (2007) ref. 14 gives pages 131-143: check against the original.
2. Idelchik, *Handbook of Hydraulic Resistance*: chapter 6 introduction, diagram 6-1 and its reference list; record
   the edition (3rd, 1994, or 4th, Begell House, 2007/2008).
3. Crawford, Cunningham & Spence (2007), doi 10.1243/0954408JPME84; accepted manuscript in QUB Pure (reviewed
   independently, see [R]); and the companion QUB paper "Prediction of pressure drop for turbulent fluid flow in 90°
   bends".

Useful:
4. ASHRAE Handbook - Fundamentals ch. 21 and the Duct Fitting Database round elbow entries (is there a smooth r/D = 1
   entry; Re correction; convention).
5. CIBSE Guide C (2007) section 4.11, and Koch (2001), IIR paper on comparisons of zeta values for ductwork components.
6. Ward Smith (1963), J. R. Aeronaut. Soc. 67:437.
7. Science and Technology for the Built Environment (2026), doi 10.1080/23744731.2026.2613624 (geometry, access).
8. Miller (1990) ch. 9; ESDU 83037 (optional).

Open but not reachable from the authoring session: Beij (1938) at nvlpubs.nist.gov; Spedding, Benard & McNally
(2004) at oatao.univ-toulouse.fr; the QUB PDFs. Either the owner supplies copies, or a later session is allowed these
hosts: nvlpubs.nist.gov, pureadmin.qub.ac.uk, oatao.univ-toulouse.fr, core.ac.uk, ntrs.nasa.gov.

## 7. Outstanding questions

1. Ito: angle and Re range of the R/D = 1.005 bend; friction convention; inlet; uncertainty; downstream window.
2. Idelchik: k_Re range at Re 26 876; zeta_fr definition; inlet; whether Ito is among its sources.
3. C7a for each source read.
4. Whether a second independent reference exists if Idelchik fails.
5. Downstream recovery length for WP3 extraction (section 4), to be settled in WP3 planning, not here.

## 8. Sources consulted

Bibliographic records and abstracts (via search):
[Ito 1960](https://doi.org/10.1115/1.3662501) ([record](https://scilit.com/publications/063322b223d8e35c82e4389d737b14e7));
[Beij 1938, NIST](https://nvlpubs.nist.gov/nistpubs/jres/21/jresv21n1p1_A1b.pdf);
[Crawford et al. 2007, SAGE](https://journals.sagepub.com/doi/10.1243/0954408JPME84) and
[QUB accepted manuscript](https://pureadmin.qub.ac.uk/ws/files/200367751/An_Experimental_Investigation_into_the_Pressure_Drop_for_Turbulent_Flow.pdf);
[Spedding et al. 2004](https://doi.org/10.1002/apj.5500120109);
[Ward Smith 1963](https://resolve.cambridge.org/core/journals/aeronautical-journal/article/flow-and-pressure-losses-in-smooth-pipe-bends-of-constant-cross-section/010BBFCA9E36A871BEB02B04D799432D);
[STBE 2026](https://doi.org/10.1080/23744731.2026.2613624);
[Ayala & Cimbala 2021](https://doi.org/10.1177/0954408920964008);
[Ruetten et al. 2005](https://doi.org/10.1063/1.1852573);
[Ohadi et al. 1990](https://experts.umn.edu/en/publications/pressure-drop-characteristics-for-turbulent-flow-in-a-straight-ci/);
[RP-1682](https://doi.org/10.1080/23744731.2016.1268904);
[ASHRAE 1941-TRP](https://www.ashrae.org/file%20library/technical%20resources/research/research%20project%20bidding/1941-rfp.pdf);
[ASHRAE Duct Fitting Database](https://www.ashrae.org/technical-resources/bookstore/duct-fitting-database);
[ASHRAE Fundamentals ch. 21](https://handbook.ashrae.org/Handbooks/F17/IP/f17_ch21/f17_ch21_ip.aspx);
[Koch on CIBSE Guide C](https://building.co.uk/chapter-and-verse/3098842.article);
[Zenodo 20917487](https://zenodo.org/records/20917487).

Open secondary sources:
[`fluids` fittings.py (MIT)](https://github.com/CalebBell/fluids/blob/master/fluids/fittings.py) (Miller, Crane, Ito via
Blevins);
[Modelica Standard Library, Fluid.Dissipation (BSD-3)](https://github.com/modelica/ModelicaStandardLibrary/blob/master/Modelica/Fluid/Dissipation.mo)
(Idelchik diagram 6-1 transcription);
[Maya HTT curved-duct correlations](https://help.mayahtt.com/tmg/topics/tmg_theory/curved_duct_correlations.html)
(Ito range);
[Eng-Tips, Crane elbow K](https://www.eng-tips.com/threads/crane-resistance-coefficient-k-factor-for-pipe-elbows.216873).

## 9. PR record

- Status: draft PR #6 (https://github.com/SAM-BIM/SAM_OpenFoam/pull/6) for owner review. Base `sow/2026-Q4`
  (`b374af44`); branch `claude/funny-tesla-zsa1cq`. Review content commit `75435e5`; reference-data commit: see the PR
  description.
- Work:
  - this document;
  - a generic reference-dataset format (owner request, 2026-12-20): schema
    `python/samfoam/schema/reference-dataset.v1.schema.json`, module `python/samfoam/reference_data.py`, tests
    `python/tests/test_reference_data.py`, store `library/reference-data/` (14 datasets, README) and a `.gitignore`
    rule for the machine-local store `library/reference-data/local/`.
  - No change to criteria, plan, K convention, `fitting-record.v1`, library coefficients or workflows.
- Decisions:
  - No reference frozen. Provisional candidates: Ito (primary), Idelchik (secondary); Crawford et al. not independent.
    Independent-review observations on Crawford et al. recorded as [R].
  - Reference datasets are evidence, separate from library records; the solver never reads them.
  - Licensing: only `permitted` datasets carry values in the committed store (Ito correlation evaluated by SAM; TU/e
    CC-BY-4.0 measurements). Restricted or unknown sources (LS, AP, IDL, ASH, RECK, SAB, AERO, ZMR) carry metadata
    only; their values live in the git-ignored local store, which is machine-local and not in Git.
- Validation: `cd python && python -m pytest -q` (local result in the PR description); shared and local stores load
  with `samfoam.reference_data.load_store`; documentation review (links, no restricted values, no internal files on
  `master`, `git diff --check`). No CFD run (no case generator, solver or post-processing change).
- Unresolved: section 7; Ito page range (131-140 vs 131-143); LS and AP terms; ALNOR curve identity (only even curves
  labelled); datasets are digitized readings with the uncertainties stated in each file.
- Next step: the owner reads Ito and Idelchik (sections 6-7) and fills the record template in
  `documentation/Reference-Selection-Criteria.md` section 4; a later owner-reviewed PR freezes the choice before any
  WP3 CFD result. Suggested for that PR: Opus, high effort, new session, Build mode (documentation with engineering
  judgement from the owner's records).
