# Building services learning tool - MVP plan

> **Snapshot.** Copied on 2026-12-20 from the owner's Claude Doc "Building services learning tool - MVP plan"
> (dated 2026-12-19). This copy is the overall product goal that the work in this repository serves. Update it by PR
> when the source changes.
>
> - Two suggestions were pending in the source when it was copied, both proposed in the session that created this
>   repository. They are listed at the end and are **not** part of the plan text.
> - Later owner decisions refine parts of it; see "Refinements recorded in this repository" at the end. Where the two
>   differ, the merged plan documents in this repository govern the CFD work.
> - Classification: planning document (it includes the business model). At a release promotion, classify it
>   separately from product documentation.

## Vision and target users

The product teaches building services by having learners design a real system end to end, with an AI tutor guiding
each step and simulation checking the result. Universities teach the theory; this teaches the work.

- **Users:** engineering students and junior building services engineers.
- **Long-term path:** concept, design, simulation, commissioning, then a monitored digital twin; later disciplines
  such as electrical and public health.
- **MVP focus:** one discipline done properly: ventilation design with real pressure-drop calculation and system
  balancing.
- **Differentiator:** learners see why a system works or fails (index run, local losses, damper settings), not just a
  duct route that avoids clashes.

## MVP scope

The MVP is one guided course: design and balance a mechanical ventilation system with heat recovery (MVHR) for a
single small building, typically one floor with 6-8 rooms.

**Learner journey**

1. Load or generate the building geometry (rooms, volumes, use).
2. Set design airflows per room from a chosen standard.
3. Route supply and extract ducts from the MVHR unit to terminals.
4. Size ducts against velocity and pressure-gradient limits.
5. Calculate friction and local (fitting) losses for every path.
6. Identify the index run and the available fan pressure.
7. Balance the system: damper settings so every terminal gets its design flow.
8. Change something (a room, a fitting, a route) and see how the whole system shifts.
9. Optional final step: full CFD of the index run, compared with the coefficient method.

**In scope:** ventilation network calc, fitting loss library, balancing, AI tutor prompts, one worked building.

**Out of scope for MVP:** heating and cooling courses, clash detection, full-system CFD, digital twin, user accounts
and payments.

## Technical architecture

The system stays interactive because the network solver is fast enough to rerun on every change; CFD never runs in the
learner's main loop.

MVP architecture: the solver runs fast; CFD only fills and checks the fitting library. The AI tutor asks questions and
explains results at every step.

```mermaid
flowchart LR
    tutor["AI tutor: asks questions and explains results at every step"]
    building["Building model<br/>rooms and airflows"] --> network["Duct network<br/>routes and sizes"]
    network --> solver["Network solver<br/>losses, index run"]
    solver --> results["Results<br/>dampers and feedback"]
    library["Fitting library<br/>K-values with sources"] -- "K per fitting" --> solver
    results -- "compare" --> indexcfd["Index-run CFD<br/>optional final check"]
    fittingcfd["Per-fitting CFD<br/>OpenFOAM, headless"] -- "fills missing fittings" --> library
    tutor -.-> building
    tutor -.-> network
    tutor -.-> solver
    tutor -.-> results
```

When a learner uses a fitting with no K-value, per-fitting CFD computes one and stores it, so the library grows over
time. The optional index-run CFD checks the coefficient method against a full simulation and shows where close-coupled
fittings break the table assumptions.

**Key calculations**

- Friction: Δp = f · (L/D) · ½ρv², with f from Colebrook; hydraulic diameter for rectangular ducts.
- Local loss: Δp = K · ½ρv²; for tees, K depends on the branch-to-main flow ratio and area ratio.
- Balancing: damper pressure on each path = index-run total pressure loss minus that path's loss.
- CFD output: K from the total-pressure drop across the fitting, minus the friction of equivalent straight duct.

**Fitting-loss sources, in order:** published tables (Idelchik's handbook, ASHRAE duct fitting data, CIBSE Guide C),
then validated CFD for anything not covered.

## Implementation phases

Each phase ends with a concrete check; move on only when it passes.

1. **Phase 0: Audit what exists.** Review SAM-BIM for geometry, rooms, MEP objects, units and export formats; decide
   whether to extend it or start a separate repo.
   - Done when: a short gap list (have / missing / build) is committed to the repo.
2. **Phase 1: Network solver.** Tree-network model of ducts, fittings and terminals; Darcy-Weisbach friction with
   Colebrook friction factor; local losses from K-values; path sums, index run, damper pressures.
   - Done when: it reproduces 2-3 hand calculations or textbook examples within rounding.
3. **Phase 2: Fitting library v1.** K-values for common fittings (bends, tees, reducers, terminals) from published
   tables, stored with source, geometry range and flow-ratio dependence.
   - Done when: every fitting in the MVP building has a traceable coefficient.
4. **Phase 3: Course content and AI tutor.** Step-by-step exercises for the learner journey, with tutor prompts that
   ask questions rather than give answers.
   - Done when: you can complete the course yourself without editing anything.
5. **Phase 4: Per-fitting CFD pipeline.** Headless OpenFOAM: parametric geometry, mesh, steady RANS solve, extract
   total-pressure loss and K.
   - Done when: CFD matches the tables for 3-5 well-documented fittings, with a mesh-independence check.
6. **Phase 5: Index-run CFD comparison.** Optional full CFD of the index run only, reported against the
   coefficient-method result.
   - Done when: a side-by-side report shows where they differ, especially close-coupled fittings.
7. **Phase 6: Pilot with real learners.** Yourself first, then at least one real beginner, then a small group.
   - Done when: beginners finish the course and can explain the index run and balancing in their own words.

## Validation

Two things must be proven separately: the engineering is correct, and the course actually teaches.

**Engineering correctness**

- Solver: regression tests against hand calculations and published worked examples.
- Fitting library: every K-value cites its source and valid range; out-of-range use is flagged, not silently
  extrapolated.
- CFD: verify against well-documented fittings before trusting it for new ones; report mesh independence and inlet
  conditions.
- Units: SI throughout (Pa, m³/s or l/s, m/s), labelled in every output.

**Learning effectiveness**

- Self-test first, to catch broken steps.
- Then real beginners: you know the material, so you cannot judge whether it teaches.
- Measure: completion, time per step, where they get stuck, and a short before/after question set on index run and
  balancing.
- Use pilot results and testimonials when approaching universities.

## Budget, tools and business model

The MVP can be built almost entirely on free tools plus one AI chat subscription.

| Need | Tool | Cost |
|---|---|---|
| Code and versioning | GitHub, existing SAM-BIM repo | Free |
| Network solver | Python or C# within SAM-BIM | Free |
| CFD | OpenFOAM (headless, scripted) | Free; runs on your own machine |
| AI tutor and coding help | One basic AI chat subscription | Monthly subscription |
| Course front end | Simple static web page | Free hosting tier |

**Business model (to test, not assumed):** free pilot first; then paid course access for individuals, and licences for
universities or engineering firms. Pricing stays an open question until pilot users confirm value.

**Long-term asset:** the growing, validated fitting-loss library may be valuable on its own, to tools, firms and future
AI systems.

## Risks, open questions and next actions

**Risks**

- Scope creep: digital twin and multiple disciplines before the first course works.
- Coefficient licensing: published fitting tables (for example ASHRAE's database) may restrict redistribution; check
  before shipping them in a product.
- CFD credibility: an unvalidated CFD pipeline can produce confident wrong numbers.
- CFD runtime: per-fitting runs on a personal machine; measure real run times in Phase 4 before promising anything.
- Teaching value unproven until real beginners use it.

**Open questions**

- Extend SAM-BIM or start a separate repo?
- Which ventilation standard sets the design airflows for the MVP building?
- Web front end or desktop (SAM-BIM WPF) for learners?
- Who are the first one or two beginner testers?

**Next actions**

- [ ] Audit SAM-BIM for what the course can reuse (Phase 0).
- [ ] Pick the MVP building and its design airflows.
- [ ] Write 2-3 hand-calculated duct examples to serve as solver tests.
- [ ] List the fittings the MVP building needs and find a source for each K-value.

---

## Pending suggestions in the source (not part of the plan)

1. Phase 4, a status bullet: "Status, 19 Dec 2026: pipeline built in SAM-BIM/SAM_OpenFoam (OpenFOAM v2606, Docker). A
   straight pipe agrees with Colebrook within 3.4% at one coarse mesh. Mesh independence and the first fitting (90°
   elbow) are not done yet."
2. Open question "Extend SAM-BIM or start a separate repo?": "For the CFD pipeline: a separate repo,
   SAM-BIM/SAM_OpenFoam, created 19 Dec 2026."

## Refinements recorded in this repository

These owner decisions were taken after the plan was written. They are recorded in merged documents here and govern
the CFD work where the plan text differs.

- **MVP building** (`documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`, section 1):
  - 85 m² single-storey two-bedroom apartment with seven spaces;
  - balanced MVHR at 40 l/s per side;
  - circular rigid ducts, 125 mm mains and 100 mm branches;
  - operating Re about 6 700-26 900.
- **CFD stays out of the learner loop, including for missing K-values.** A CFD coefficient enters a generated store
  and becomes usable only after approval; the plan's "per-fitting CFD computes one when a learner needs it" is
  replaced (Phase 4 plan, section 3; `library/`).
- **One K convention for solver, library and CFD:** excess K, with friction counted once over the full centreline
  length (`documentation/K-Convention.md`).
- **Phase 4 is staged as milestone M1:**
  - WP0: convention and contract (merged);
  - WP1: wall-resolved straight pipe and mesh study;
  - WP2: extraction machinery;
  - WP3: one 90° elbow.

  Each has numeric gates fixed before results (Phase 4 plan, sections 5-6).
- **References for CFD validation** are chosen by written criteria before results
  (`documentation/Reference-Selection-Criteria.md`).
- **Phase 0 for the duct network and learner interface** (`documentation/Phase0-SAM_UI-Ductwork-Architecture.md`,
  owner decisions 2026-12-20):
  - SAM_UI (WPF desktop) is the MVP learner interface (D2), which closes the open question "Web front end or desktop"
    for the MVP;
  - persistent network data in SAM, calculations in SAM_Systems, after a persistence prototype (D1);
  - engineering results use approved coefficients only; synthetic values in tests only (D3);
  - smooth ducts, rho 1.204 kg/m3, nu 1.516e-5 m2/s, 20 degC (D4).
