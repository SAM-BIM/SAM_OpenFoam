# Phase 0: SAM_UI as the learner desktop interface - architecture and gap assessment

Status: **revision 3 (documentation only).** Revision 1 was the architecture proposal
of 2026-12-20, independently reviewed (GPT, supplied by the owner). The owner approved its overall direction and
decided D1-D6 (section 10). Revision 2 (PR0, merged) includes the six review findings (section 11). Revision 3 folds in
the owner's proposed plan amendment of 2026-12-20 (issue #7: duct fitting evidence and mixed sections) and the CIBSE
Guide C source note; it adds section 17, the port cross-section rule in section 6, and changes to sections 12, 13 and
16. **D1-D6, the milestone order and the production-CFD hold are unchanged.** **Nothing here is implemented
in C#**, and no other repository is changed.

This document is the MVP plan's Phase 0 deliverable ("audit what exists; gap list have / missing / build",
`documentation/MVP-Plan-Building-Services-Learning-Tool.md`) for the duct network, the learner desktop interface and
the network solver. The per-fitting CFD work stays governed by `documentation/Plan-Phase4-WallTreatment-MeshStudy-Elbow.md`
and `documentation/K-Convention.md`. **CFD is never part of the interactive learner workflow; production CFD stays on
hold.**

Source reviewed read-only on `sow/2026-Q4`: SAM `4a43dc4`, SAM_UI `45263ff`, SAM_Systems `f0838ca`, SAM_OpenFoam
`b374af4`. Each repository's `AGENTS.md` and `PROJECT_PROGRESS.md` were read. File references below are relative to
those repositories at those commits. SAM_Tas was **not** inspected.

## 1. Context and summary

The learner workflow:
- loads the 85 m² seven-space apartment (balanced MVHR at 40 l/s per side, circular rigid 100/125 mm ducts);
- reuses the existing `VentilationTerminal` objects and their design airflows;
- places the MVHR unit and the terminals;
- draws and edits circular duct routes on the floor plan (snapping, elbows, tees, branches, diameters, elevations);
- switches between 2D and 3D on the same network;
- colours ducts by airflow, velocity, friction gradient, pressure loss, cumulative loss and index run;
- shows selectable results and calculation breakdowns;
- later supports balancing exercises and an AI tutor.

**Conclusion.** SAM_UI is a sound host and is approved as the MVP desktop interface (D2). Its model, views, selection,
undo/redo, persistence, legends and per-view overlays already exist and fit. The largest gap is **interactive
editing**: SAM_UI has no drawing or editing tools at all. The **calculations** belong in a new, WPF-free project in
SAM_Systems. The **persistent network data** belongs in `SAM.Analytical` unless the persistence prototype (milestone
M1) shows that data defined in SAM_Systems round-trips safely through every SAM application (D1).

## 2. Evidence: what exists

| Area | What exists (file) | Fit for this work |
|---|---|---|
| Design terminal | SAM `SAM/SAM.Analytical/Classes/VentilationTerminal.cs`: `FlowClassification` (supply/extract), `DesignFlowRate_Lps` (nullable: null = not established, which is not zero), optional `Location` (Point3D), `Move`/`Transform`, JSON. Kept apart from the Part F requirement by design; zero, one or many per space; implements `IAnalyticalEquipment` so the cluster accepts it. | **Reuse as is.** Flows come from here. Placing a terminal writes only `Location`. No schema change. |
| Relations and duties | `Query.VentilationTerminals`, `VentilationTerminalDesignDuty_Lps`, `VentilationSystemDesignDuty` ("derived, never stored"). Space-Terminal-System are `AdjacencyCluster` relations. `Modify.RealizePartFVentilationTerminals` creates one terminal per requirement, without `Location`. | Reuse. Network flows are derived the same way. Placement is a learner step. |
| Equipment, systems | `AirHandlingUnit : ComplexEquipment` (no location); `VentilationSystem : MechanicalSystem`. `AdjacencyCluster.IsValid` (`AdjacencyCluster.cs` line 1020) accepts only listed families: `IPanel`, `ISpace`, `Zone`, `MechanicalSystem`, results, constructions, `ISAMInstance`, `ISAMType`, `IAnalyticalEquipment`, `IAirMovementObject`, `DesignDay`, …. **A plain `SAMObject` is rejected.** | Persistence needs a supported family; see section 4. |
| 2D plan | SAM_UI `WPF/SAM.Geometry.UI.WPF/Controls/FloorPlan2DControl.cs`: DrawingVisual plan, **on by default** (`ViewportControl` lines 25-40; `SAM_UI_FLOORPLAN_2D=0` falls back to Helix ortho; the class comment still says "experimental", which is stale). It has `Plane`, `WorldToScreen`, `ViewChanged`, a screen-space `Overlay`, hit-testing to the `SAMObject` tag, hover, Ctrl multi-select, Esc, and camera persistence. It renders only `Face3DObject`, `Segment3DObject` and `Text3DObject`; pen thickness is in world metres. | Strong base. **Missing:** input/tool hook, screen-to-world helper, point/polyline/arc rendering. Shift+Left already means pan. |
| 3D, 2D/3D switch | `ViewportControl.xaml.cs`: one control per view tab; `Mode` selects the 2D canvas, Helix 3D (default) or SharpDX 3D (`SAM_UI_VIEWPORT_SHARPDX`). All three render the **same** `GeometryObjectModel` and raise the same selection events. Both 3D paths draw Mesh3D, Extrusion, Segment, Polyline, Point and Sphere objects. Helix 3D has no in-place re-skin. | **The sync mechanism exists**: duct geometry goes into the shared `GeometryObjectModel`, tagged with the duct object. |
| Model to view | SAM_UI `SAM.Analytical.UI/Convert/ToSAM/GeometryObjectModel.cs` `ToSAM_GeometryObjectModel(model, viewSettings)` (spaces, panels, apertures; cached), called from `AnalyticalWindow.UpdateTabItem` (about line 4080) before the Part F and Ventilation Design overlays. | Duct geometry is appended there. |
| Design airflow overlay | `DesignAirFlowRenderer` (WPF) and `DesignAirFlowFloorPlanOverlay` (UI-free positions): reads only `VentilationTerminal.DesignFlowRate_Lps`; owns its own child of `Overlay`; expensive `Load`, cheap `Draw`; labels placed with `PartFTagPlacement`/`Solver2D`; Part F tags as read-only obstacles. Per-view `DesignAirFlowViewSettings` under `AnalyticalViewSettingsParameter.VentilationDesignAirflow`. | **The pattern to copy** for duct labels, arrows, index-run highlight and the edit preview. Kept as it is. |
| Legend, colour | SAM_UI `SAM.Core.UI/Classes/Legend.cs`, `LegendItem`, `LegendControl` (one per viewport). `Query.LegendItemDictionary` makes one item per distinct rounded value. `ParameterColouring` covers Space, Panel and Aperture. Palettes are in SAM `SAM.Core/Variables/PaletteDefinitions.cs`. | Reuse control and palettes. **Missing:** a binned legend, and a rule for duct vs space colouring sharing the one legend. |
| Selection | `ViewportControl.Select/SelectedSAMObjects<T>`; selection kept by Guid across regeneration; `PartFSelectionResolver` searches the whole selection by Guid. | Reuse; duct elements must be `SAMObject`s. |
| Undo/redo | SAM_UI `SAM.Core.UI/Classes/UIJSAMObject.cs`: a compressed whole-model snapshot per `SetJSAMObject` (off the UI thread, depth 20); `IModification.Undoable`; `Reload` regenerates the open views behind a progress window. | **Reuse unchanged**, one commit per gesture. The SAM.Core `ActionManager` (parallel runner) and the Geometry.UI.WPF `ActionManager` (highlight/select) are not command stacks. |
| Persistence | `.sam` JSON; `"_type"` = `TypeName,AssemblyName`, resolved over the **loaded** assemblies (SAM `SAM.Core/Query/Type.cs`). An unresolved type probably yields no object (`Create.IJSAMObject` returns default; to be confirmed in M1). | Reuse; the assembly that defines persisted types matters (section 4). |
| Docked panel | `ThermalPerformanceControl`, toggled from View > Panels with a width-0 column. | Pattern for the results panel. |
| Dialog style | SAM_UI `AGENTS.md` Part O conventions, `Themes/PartOStyles.xaml`. | Mandatory for new windows. |
| SAM_Systems | `netstandard2.0`, depends only on SAM build output. `SAM.Core.Systems` (`SystemComponent`, `SystemConnection` with connector indices, `SystemPlantRoom`), `SAM.Analytical.Systems` (Tas plant components, e.g. `SystemDamper.DesignPressureDrop`, `SystemFan`), `SAM.Geometry.Systems` (schematic display geometry). CI **runs** `SAM.Analytical.Systems.Tests` (`.github/workflows/build.yml` line 164). Referenced by `SAM.Analytical.UI.WPF`; deliberately **not** by `SAM.Analytical.UI` (csproj comment, lines 62-75). | Right home for the calculation project. The plant schematic classes are lumped Tas components, not spatial ducts. |
| Fitting library | SAM_OpenFoam `library/` (approved store **empty**), schema `fitting-record.v1`, `samfoam.library.check_use`, `K-Convention.md`, `samfoam.physics`. | Solver contract. Python physics is an independent reference. |
| Reference networks | `documentation/Duct-Network-Hand-Calculations.md`, `python/samfoam/duct_reference.py`, `python/tests/data/duct_reference_*.json` (**this PR**). | Acceptance vectors for the C# solver. |
| Apartment model | Not found in SAM, SAM_UI, SAM_Systems or SAM_OpenFoam. | Planned dedicated fixture (D5, milestone M10); not created yet. |

## 3. Gap list (have / missing / build)

| Need | Have | Missing | Build in |
|---|---|---|---|
| Rooms, terminals, design flows | Yes (`VentilationTerminal`, Part F realisation) | Terminal locations | M7 (Place Terminals) |
| Persistent duct network | No | Data types in a cluster-valid family, relations | M1 prototype, M2 |
| Fitting geometry | No | Centreline, trimming, reference planes, overlap checks (section 6) | M2 |
| Network solver | No | Design-flow solver, statuses, breakdown | M4 |
| Coefficients | Schema, rules, empty store | C# provider; approved records for bends, tees and reducers | M5; fitting library v1 (MVP Phase 2) |
| 2D/3D display | Shared geometry pipeline | Duct geometry, binned legend, view settings | M3, M6 |
| Editing | Selection only | Tool hook, snapping, draw/modify tools | M7, M8 |
| Results UI | Docked panel pattern | Results panel, breakdown, export | M6, M9 |
| Undo, save | Yes | Nothing beyond committing per gesture | M7 |
| Test fixture | Hand-calc networks (PR0) | Seven-space apartment fixture | M10 |

## 4. Persistence (finding 1, D1)

`DuctNetwork : SAMObject` alone is rejected by `AdjacencyCluster.IsValid`. Candidate families:

| Family | Assessment |
|---|---|
| `IAirMovementObject` | **Rejected.** It is the inter-zone air movement (IZAM) family: `SpaceAirMovement` and `AirHandlingUnitAirMovement` implement it. SAM_UI "Remove IZAMs" (`Modify.RemoveAirMovementObjects<IAirMovementObject>`) and the Grasshopper IZAM components **delete every object of this family**. `Modify.PreparePartOIteration` regenerates them (`AddAirMovementObjects`). A duct network there would be deleted or treated as simulation air movement. |
| `MechanicalSystem` | Not recommended. A network is the distribution of a system, not a system. Simulation exporters treat systems as simulation objects (SAM_Tas behaviour not inspected). |
| `IAnalyticalEquipment` | **Recommended candidate.** The `VentilationTerminal` precedent: implemented so that the cluster accepts the object, explicitly without making it an equipment section. In SAM, SAM_UI and SAM_Systems the only generic consumer found is `AnalyticalModel.GetEquipment()`, and it has no callers there. |
| `ISAMInstance`/`ISAMType` | Not assessed in depth; the instance-of-type semantics do not fit a network. |

**Recommendation (to be confirmed by M1):**
- The persistent data types (`DuctNetwork`, `DuctNode`, `DuctSegment` and their value types) go in **`SAM.Analytical`**
  and implement `IAnalyticalEquipment`. Each `DuctNetwork` is related to its `VentilationSystem` by an `AdjacencyCluster`
  relation.
- Calculations go in SAM_Systems.
- Data types move to SAM_Systems only if M1 shows safe round-tripping in every application.

**Milestone M1, persistence prototype** (separate PR, test code plus a minimal type behind a prototype flag or in a
test assembly):
1. The cluster accepts the object.
2. JSON and `.sam` round-trip are lossless in SAM.Tests.
3. Behaviour when the defining assembly is **not loaded**: is the object dropped, kept or does it fail? Recorded.
4. Open, edit and save in SAM_UI; open and save in a Grasshopper definition; open and save through SAM_Tas export
   and import paths. The network either survives or is reported as removed, **never silently lost**.
5. "Remove IZAMs", AddVent PartF, `RealizePartFVentilationTerminals`, Part O Prepare Iteration and Clean leave the
   network unchanged.
6. Part F results are byte-identical with and without a network present.

Terminal binding (open decision E2): a `DuctNode` must know which `VentilationTerminal` it serves. Options:
- a Guid on the node, which contradicts the "related, not referenced" doctrine in `VentilationTerminal`;
- a relation `DuctNetwork`↔`VentilationTerminal`, plus a node-to-terminal map inside the network.

M1 decides, with a stale-reference check either way.

## 5. Calculation statuses (finding 2, D3)

Every result has exactly one status:
- **invalid**: the network breaks a model rule (not a tree, more or fewer than one unit per network, a terminal
  connected twice or not at all, degree > 3, non-positive diameter, zero or negative design flow, overlapping
  fittings, an expansion that is not an expansion in the flow direction, a diameter change without a
  reducer/expansion). **No numbers**; findings only.
- **incomplete**: valid, but a value that can change the result is missing: an approved coefficient is absent, a
  coefficient is outside its validity (never extrapolated), or a terminal duty is not established. Known individual
  contributions (segment friction, known fitting losses, known partial path sums labelled "known part") may be shown.
  **The index run, the required fan/network pressure and the damper (balancing) pressures are not shown**, because
  the missing values could change them.
- **complete**: every input is known and in range. Only then are the index run, required network pressure and damper
  pressures shown.

Under D3, engineering results use **approved** coefficients only. Synthetic values are allowed in tests only and are
labelled `synthetic-test-only` (`python/tests/data/duct_reference_networks.json`). Consequence: until the fitting
library has approved records for the fittings in a design, that design's result is **incomplete**. The UI says so
plainly, and the tutor uses it as a teaching point.

## 6. Physical fitting geometry (finding 3)

The calculation geometry and the rendered geometry come from **one** derivation, consistent with `K-Convention.md`
(friction once over the full centreline length; K_excess between the fitting's reference planes).
- **Drawn vertices and centreline.** The learner draws vertex to vertex. The centreline is derived from the vertices:
  straight portions plus fitting centrelines. Reported lengths are centreline lengths; the drawn length is shown for
  comparison.
- **Bends.** Angle θ from the two legs. Centreline radius R_c = (R/D)·D, with R/D from the bend type (default per
  family, open decision E4). Tangent trim t = R_c tan(θ/2) on each leg. Arc length R_c θ. Reference planes = the two
  tangent planes. L_eq = R_c θ (K-Convention §3).
- **Sudden expansion and contraction.** Zero length; reference planes coincide. **Zero length does not imply zero
  loss** (Borda-Carnot; hand calculation B1).
- **Reducers.** Conical length from the fitting definition (L_eq provisional, K-Convention §3).
- **Tees.** Per-path centreline from the combined-duct plane to the path's outlet plane. L_eq is **provisional and
  not yet enforced**: until the first tee record fixes it, tee legs have zero length and all duct length is counted
  as duct (stated in every tee result). K is per path, on the combined-flow velocity, dividing or combining by
  direction.
- **Minimum available length.** On each segment, the trims of the fittings at both ends must fit within its drawn
  length. Otherwise the fittings **overlap** and the network is invalid (hand calculation B2).
- **Close coupling.** If the straight length between two fittings is shorter than a configurable threshold (open
  decision E5, typically a few diameters), the result is flagged: the table K assumes developed flow, and the
  optional index-run CFD comparison (MVP Phase 5) exists to show where this matters.
- **Rendering.** 2D draws the trimmed straights and the arc (or a polyline approximation) at duct width. 3D sweeps a
  tube along the same centreline. The displayed duct is the one that is calculated.
- **Port cross-sections (amendment, revision 3).** Every port carries a cross-section: shape, dimensions, local
  orientation (local axes), area A, wetted perimeter P and hydraulic diameter D_h = 4A/P. Material roughness is a
  separate property of the segment or material, never part of the cross-section. Calculation, 2D and 3D use the same
  derivation. The MVP implements **circular ducts only**; the data model reserves width, height and local axes so that
  rectangular and mixed networks (stage two) need no redesign. Information that distinguishes fittings of the same
  hydraulic diameter is preserved: bend plane, radii, turning vanes, transition angles and connector shapes. **A round
  fitting coefficient is never selected by hydraulic diameter alone.** Guide C notes that bend and tee factors depend
  on size and aspect ratio (section 17.7).

Regression cases (finding 4, corrected):
- **coincident reference planes in an unchanged straight duct** give K = 0 (A2);
- **a finite straight segment treated as a fitting** gives K_gross = f L/D and K_excess = 0, with the same Δp (A3);
- **a zero-length sudden expansion has a non-zero loss** (B1, 0.506 Pa at 20 l/s, 100→125 mm).

"Zero length ⇒ K = 0" is **not** a general rule.

## 7. Supply, extract and the unit (finding 5)

- **Two networks per system:** supply (air from the unit spigot to the terminals) and extract (terminals to the unit
  spigot). Each has its own tree, its own **independent index run** and its own required network pressure. Hand
  calculations C1 and C2 have their index runs on different paths.
- **Tees by direction:** dividing in supply, combining in extract, with different coefficients, each on the
  combined-flow velocity.
- **Network pressure vs unit losses:** a network result is the total-pressure loss of the ductwork between the unit
  spigot and the index terminal. The unit's internal losses (heat exchanger, filters, casing) are manufacturer data
  and are **not** part of the network. The unit's outdoor-air intake and exhaust ducts are separate networks (later
  milestone), not the room side. The tool compares each side's requirement with the unit's available external
  pressure; it never adds internal losses into network results silently.
- **Balancing (later):** damper pressure = index-run loss minus path loss (shown only when complete). An operating
  mode (fan curve, damper K, nonlinear solve) is a later milestone.

## 8. Repository and class responsibilities

| Repository / project | Responsibility | Proposed classes (indicative names) |
|---|---|---|
| **SAM** `SAM.Analytical` (per D1/M1) | Persistent network data, JSON, cluster validity, relations | `DuctNetwork : SAMObject, IAnalyticalEquipment` (direction, nodes, segments, design criteria reference); `DuctNode` (Point3D, kind UnitSpigot/Terminal/Junction/Fitting/FreeEnd, fitting override, optional damper); `DuctSegment : SAMObject` (end nodes, diameter [m], optional roughness); `DuctDesignCriteria` (ρ, ν, ε, configurable limits). |
| **SAM_Systems** `SAM.Analytical.Systems.Ductwork` (new, netstandard2.0, no WPF) | Calculations: validation, geometry derivation (section 6), fitting derivation, solver, statuses, coefficient provider, edit operations as pure functions | `DuctNetworkGeometry` (centreline, trims, reference planes, overlap and close-coupling findings); `DuctFitting` (derived Bend/Tee/Reducer/Expansion/Terminal); `IFittingCoefficientProvider`, `FittingLibraryCoefficientProvider` (active approved v1 records; licensing, validity; never extrapolates); `DuctNetworkSolver`; `DuctNetworkResult` (status, findings, `DuctSegmentResult`, `DuctFittingResult`, `DuctPathResult`, `CalculationTerm`: formula id, inputs, units, value); `Modify.AddDuctRun/SplitDuctSegment/MoveDuctNode/SetDuctDiameter/SetDuctElevation/DeleteDuctElements/ConnectTerminal`; diagnostics per SAM `docs/DIAGNOSTICS_STANDARD.md`. |
| **SAM_Systems** `SAM.Analytical.Systems.Tests` | Solver and provider tests, run in CI | PR0 vectors, hand cases, invariance and property tests, cache invalidation. |
| **SAM_UI** `SAM.Analytical.Systems.UI` (new, UI-free) | Presentation without WPF; keeps `SAM.Analytical.UI` free of SAM_Systems | Duct geometry objects for 2D/3D (tagged with the duct objects), `DuctColourMode`, binned legend builder, label text, `DuctSnapEngine`, tool state machines, `DuctNetworkViewSettings`. |
| **SAM_UI** `SAM.Geometry.UI.WPF` | Generic minimal input hook | `IFloorPlanTool`, `FloorPlan2DControl.ActiveTool`, `ScreenToWorld`. |
| **SAM_UI** `SAM.Analytical.UI.WPF` | Ribbon, tools, renderers, panel, windows | `AnalyticalWindow.Ductwork.cs` (partial); `DuctNetworkRenderer` (overlay); `DuctNetworkPanel` (docked); `DuctCalculationBreakdownWindow` (Part O styles); `DuctDrawTool`, `DuctModifyTool`, `PlaceTerminalTool`, `PlaceUnitTool`. |
| **SAM_UI** `SAM.Analytical.UI` | One per-view parameter, `AnalyticalViewSettingsParameter.DuctNetwork`, unless that adds a dependency on SAM_Systems; in that case the value is registered from the UI-free project (settled in M3). | |
| **SAM_OpenFoam** | Fitting library, schema, K convention, Python reference physics and vectors, hand calculations. CFD unchanged. | This document; `Duct-Network-Hand-Calculations.md`; `samfoam.duct_reference`. |

The existing SAM_Systems plant classes are **not** extended. A later bridge may write the index-run pressure into
`SystemFan`/`SystemDamper.DesignPressureDrop` for Tas export.

Rules kept throughout:
- network results are derived, never stored;
- nothing writes `PartFSpaceData` or Part F results;
- the only existing-object write is `VentilationTerminal.Location`;
- no OpenFOAM call anywhere in the learner path.

## 9. Interaction, ribbon, 2D/3D synchronisation, result caching

**Ribbon tab "Ventilation"** (D6), after Edit. Existing Part F and Part O buttons stay where they are.

| Group | Controls |
|---|---|
| Network | New Network (pick `VentilationSystem`; creates supply and extract) · Place Unit · Place Terminals · Check |
| Draw | Select/Modify (default) · Supply Duct · Extract Duct · Branch · Delete |
| Snap | Endpoints · Duct (perpendicular foot, creating a tee) · Terminals/Unit · Grid 0.05 m · Orthogonal/45° (F8) |
| Size | Diameter (100, 125, 150, 160 mm …) · Elevation [m above floor] · Apply to selection |
| Results | Colour by (None, Airflow, Velocity, Friction gradient, Segment Δp, Cumulative Δp, Index run) · Labels · Show index run · Results panel · Calculation breakdown · Export CSV |
| Learn | Balancing, Tutor: disabled, with a tooltip saying they come later |

**Interaction:**
- Draw on 2D views: click places vertices with snapping; Enter or double-click finishes; Backspace removes the last
  vertex; Esc cancels. The preview is drawn in the overlay. The run is committed **once** on finish, as one undo step.
- Modify: select, drag with a live preview, commit on release, Delete.
- 3D views: inspect, select and colour only in the MVP.
- Input conflicts: while a tool is active it gets input first; pan by middle mouse and wheel (Shift+Left normally
  pans); orthogonal snap is a toggle (F8); Esc cancels the tool before it clears the selection.
- The legacy 2D path (`SAM_UI_FLOORPLAN_2D=0`) disables editing, with a tooltip saying why.

**Results panel:** Q, v, Re, f, R [Pa/m], L, Δp; for a fitting: type, K, source and validity, v_ref, Δp; the path,
cumulative Δp and damper Δp. When the result is **incomplete**, the panel states what is missing and shows no index
run, network pressure or damper values. Status is never shown by colour alone.

**2D/3D synchronisation:**

```
AnalyticalModel (UIAnalyticalModel: undo/redo, save)                single source of truth
  └─ AdjacencyCluster: Spaces, VentilationTerminals (Location), VentilationSystem, DuctNetwork (supply), DuctNetwork (extract)
          │ commit once per gesture → SetJSAMObject → Reload
          ▼
DuctNetworkGeometry (SAM_Systems)  →  DuctNetworkSolver  ← FittingLibraryCoefficientProvider (approved v1)
          ▼ DuctNetworkResult (derived; status complete / incomplete / invalid)
Per view: ToSAM_GeometryObjectModel(...) + duct geometry (same tagged objects, 2D or 3D form)
          ▼
ViewportControl: 2D FloorPlan2DControl | 3D Helix or SharpDX   → same Guids → same selection and colours
DuctNetworkRenderer (2D overlay): labels, arrows, index run, live edit preview;  IFloorPlanTool (2D only)
DuctNetworkPanel: selection by Guid + result
```

Duct geometry is appended in the WPF layer after `ToSAM_GeometryObjectModel`, which keeps `SAM.Analytical.UI` free
of SAM_Systems. The selection is re-applied by Guid when the tab changes. 2D shows all ducts of the storey projected
onto the plan, those above the cut plane dashed, with riser symbols.

**Result caching (finding 6).** A cached result is valid only for the exact inputs it was computed from. The cache key
is a hash of:
- the network topology, geometry, diameters, roughness overrides and fitting overrides;
- for every bound terminal: its existence, `FlowClassification` and `DesignFlowRate_Lps`;
- the `DuctDesignCriteria` (ρ, ν, ε, limits);
- the coefficient-library identity: store location, a content hash of the active approved records, and the schema
  version;
- the solver version.

Changing any of these invalidates the cached result. The cache is in memory only; nothing derived is persisted. At
apartment scale a full recompute takes milliseconds, so "recompute on every model revision" is an acceptable fallback
if a key cannot be formed. Tests mutate each input in turn and assert the result changes or is recomputed (M4).

## 10. Owner decisions (2026-12-20)

| Id | Decision |
|---|---|
| D1 | Persistence prototype first (M1). Prefer persistent data in `SAM.Analytical` and calculations in SAM_Systems, unless the prototype shows safe cross-application round-tripping for SAM_Systems-defined data. |
| D2 | SAM_UI WPF approved as the MVP desktop interface (closes the MVP plan's open question for the MVP; the solver stays UI-free, so the web remains possible later). |
| D3 | Approved coefficients for engineering calculations; synthetic values in tests only. |
| D4 | Initial reference: smooth ducts, ρ 1.204 kg/m³, ν 1.516e-5 m²/s, 20 °C. Design limits configurable. |
| D5 | Plan a dedicated reproducible seven-space apartment fixture; do not create it yet. |
| D6 | Ventilation ribbon tab and docked results panel approved. |

## 11. Independent review findings and how they are handled

| # | Finding | Handling |
|---|---|---|
| 1 | `DuctNetwork : SAMObject` alone is rejected by `AdjacencyCluster.IsValid`; consider a supported interface including `IAirMovementObject`; prefer `SAM.Analytical` data; separate persistence prototype. | Section 4: `IAirMovementObject` rejected with evidence (IZAM removal and regeneration); `IAnalyticalEquipment` recommended; data in `SAM.Analytical`; milestone M1. |
| 2 | Never present a definitive index run, required fan pressure or balancing pressure when missing coefficients could change the result; distinguish complete/incomplete/invalid. | Section 5; reference evaluator and tests (C3, C5, B2, C4). |
| 3 | Define centreline lengths, bend radii, tangent trimming, reference planes, minimum lengths, overlap diagnostics; keep calculation and rendering consistent. | Section 6; B1 and B2 in the hand calculations and tests. |
| 4 | Zero length does not imply K = 0; the regression applies to coincident planes in an unchanged straight duct; add a sudden-expansion counterexample. | Section 6 regression list; A2, A3, B1. |
| 5 | Separate directions, dividing and combining tees, independent index runs, external pressure; network pressure vs internal MVHR losses. | Section 7; C1 and C2. |
| 6 | Cache invalidation must cover duties, topology, geometry, criteria and library identity. | Section 9 "Result caching". |

## 12. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | No editing infrastructure; `AnalyticalWindow.xaml.cs` is 4.8k lines. | Partial files; tool logic in UI-free classes. |
| R2 | Commit cost per edit (model clone, snapshot, regenerating all views). | One commit per gesture; preview in the overlay; measure with `PerformanceLog` (target < 300 ms on the apartment). |
| R3 | Persisted types dropped by applications that do not load their assembly. | M1 prototype; data in `SAM.Analytical` by default (D1). |
| R4 | One legend per view, distinct-value grouping. | Binned legend; ducts own the legend when a duct mode is on. |
| R5 | 2D renders only Face/Segment/Text. | Segments at duct width; arcs as polylines of segments; symbols as faces. |
| R6 | Input conflicts (Shift+Left pan, Ctrl multi-select, Esc). | Tool-first input, F8 ortho, middle-button pan. |
| R7 | The legacy 2D path has no hook. | Editing disabled there, with an explanation. |
| R8 | Approved library empty; tee K needs flow and area ratio while schema v1 holds one point per record; licensing. | Results incomplete until approved records exist (D3); fitting library v1 is MVP Phase 2. |
| R9 | Python and C# use-rules drift. | Shared fixtures (`library/examples`, PR0 vectors) pinned by SHA. |
| R10 | Physical basis changes results. | D4; criteria shown in the breakdown; configurable limits. |
| R11 | Picking at overlapping Z (risers). | Riser symbol, Tab to cycle, numeric elevation. |
| R12 | SAM_UI CI builds but runs no tests. | Solver tests in SAM_Systems CI; UI tests run locally on Windows with recorded evidence; CI test step is open decision E10. |
| R13 | Cross-repository dependency order. | Merge dependencies first; check dependency selection in the CI log (AGENTS.md). |
| R14 | `SAM.Analytical.UI` deliberately free of SAM_Systems. | Geometry merged in the WPF layer; new UI-free project. |
| R15 | Low-Re flows: small terminals can fall below Re 4 000, where Colebrook is indicative only. | Finding raised per segment; still computed, but labelled. |
| R16 | Source conventions differ (friction included or not, reference velocity, pressure planes, edition); a coefficient copied between sources can double-count friction or use the wrong velocity. | Section 17.3 and 17.5: record the convention per source; reconcile to full-centreline friction plus K_excess before approval; no silent conversion. |
| R17 | Tee data are keyed by diameter ratio in one source and area ratio in another (Crane TP-410 gap, section 17.6). | Both interpretations stay unapproved until the original table and its footnotes are checked. |
| R18 | Licensed tables (CIBSE, ASHRAE, DFDB, Crane) copied into Git. | Cite edition, section and table number only; values stay in licensed local copies; only records with `redistribution = permitted` are committed (`library/README.md`). |

## 13. Milestones (incremental PR roadmap)

Each is a focused, owner-reviewed PR into `sow/2026-Q4` of the named repository, with its own PR record. Dependencies
merge first. Tracking issue: see the PR0 record.

| M | Repository | Scope | Done when |
|---|---|---|---|
| M0 (PR0) | SAM_OpenFoam | This document; hand calculations A-C; Python reference evaluator and vectors; tracking issue. | Docs reviewed; `pytest` green; vectors match the independent hand calculations. |
| M1 | SAM (+ manual SAM_UI/GH/Tas checks) | **Persistence prototype** (section 4, items 1-6). | Evidence recorded; D1 confirmed or revised; terminal binding (E2) decided. |
| M2 | SAM (+ SAM_Systems) | Network data model (per M1); validation; geometry derivation (section 6); JSON. **Port cross-sections** (shape, dimensions, local axes, A, P, D_h = 4A/P; circular only, rectangular fields reserved; roughness separate). | Tests green in CI; B2-style overlap and C4-style loop rejected; D_h equals 4A/P for circular ports. |
| M3 | SAM_UI | **Early read-only 2D/3D visual prototype**: network from a file or fixture shown in 2D and 3D from one geometry derivation (same cross-section derivation); selection across tabs; colour by geometric properties (diameter, direction). **Independent of solver completion.** | On Windows, the same network shows in 2D and 3D with identical selection. |
| M4 | SAM_Systems | Solver v1 (design flow, statuses, breakdown, cache key). **SD5-9 tee arithmetic check** (section 17.2) added to the tests as an arithmetic check only; source friction reconciled with full-centreline friction plus K_excess (section 17.3). | Reproduces the PR0 vectors and hand calculations; the SD5-9 figures reproduce; invariance, property and cache-invalidation tests pass in CI. |
| M5 | SAM_Systems | Coefficient provider (approved v1 records, use rules, licensing, library identity hash). **Coefficient screening** (section 17.5): correlations, manufacturer records, licensed local datasets and approved CFD predictions pass the same eligibility checks; library identity in the cache key. | Same decisions as `check_use` on shared fixtures; no extrapolation and no silent zero fallback; a case with a path lacking an approved record stays incomplete. |
| M6 | SAM_UI | Result colouring, binned legend, results panel; incomplete/invalid presentation. | Panel numbers equal the solver; incomplete never shows an index run. |
| M7 | SAM_UI | Tool hook, snapping, Draw Supply/Extract, Place Unit and Terminals; one commit per gesture; undo; save and reopen. | Snap and tool tests; latency measured; manual draw, undo and reopen pass. |
| M8 | SAM_UI | Modify: drag, split into a tee or branch, delete, diameter and elevation, risers. | Tests; manual acceptance. |
| M9 | SAM_UI | Calculation breakdown window, CSV export, labels, index-run highlight. | Breakdown equals the solver; Part O style review. |
| M10 | SAM_OpenFoam or SAM (test data) | Dedicated reproducible seven-space apartment fixture (D5) with a hand-calculated network. | Fixture committed with provenance; hand calculation reviewed. |
| M11 | Evidence | Native Windows acceptance on the apartment (section 14); MVP Phase 1 gate. | Recorded PASS/FAIL per step; Part F unchanged. |
| Later | SAM_Systems, SAM_UI | Operating-mode solver for balancing; tutor hooks (`CalculationTerm` and findings as JSON); library packaging (SAM_Deploy); outdoor-air and exhaust networks; Tas export of fan pressure. | Separate plans. |

The fitting library v1 (MVP Phase 2: approved records for the apartment's bends, tees and reducers, with licensing
cleared) runs in parallel. A **complete** apartment result needs it.

## 14. Minimal first working prototype

M1-M4 plus reduced M6 and M7, supply side only:
1. Open the apartment.
2. Place the unit and the terminals.
3. Draw the supply duct with Endpoint, Terminal and Orthogonal snaps; branch through the Duct snap (creates a tee).
   One diameter per run; one elevation.
4. Solve. Friction is exact. Fittings are derived and looked up in the approved store. Missing coefficients make the
   result incomplete: known contributions only, no index run.
5. Colour by velocity, with the binned legend, in 2D. The same network is shown in 3D (view only).
6. Results panel.
7. Undo/redo, save and reopen.

Acceptance: the friction contributions match an independent hand calculation of the drawn network; 2D/3D selection
is consistent; Part F output is identical; one undo step per drawn run.

## 15. Testing and native Windows acceptance

**Automated:**
1. *Solver, in SAM_Systems CI:* the PR0 vectors; mass conservation; invariance (reversed drawing order, translation,
   splitting at a straight node); the corrected regressions (A2, A3, B1); property tests on random trees (index run =
   maximum path, damper Δp ≥ 0 and 0 on the index run); status rules (incomplete never shows an index run; invalid
   gives no numbers); cache invalidation for every key input.
2. *Model and persistence, in CI:* JSON and cluster round-trip; the M1 checks.
3. *Coefficient provider, in CI:* shared fixtures give the same accept/flag decisions as `check_use`.
4. *UI-free presentation, local Windows:* 2D and 3D geometry carry identical Guids; rendered centreline = calculated
   centreline; bins; snapping; tool state machine.
5. *Headless WPF, local Windows:* the renderer owns its own overlay child; tool-first input.
6. *Compatibility:* Part F output byte-identical; `VentilationTerminal` JSON unchanged except `Location`; existing
   SAM_UI tests green; Part O Prepare Iteration runs.

**Native Windows acceptance script** (recorded, with screenshots):
1. Open the apartment fixture: 7 spaces, terminals, flows.
2. New Network, Place Unit, Place Terminals, draw supply and extract.
3. Compare the panel numbers with the fixture's hand calculation. With missing approved coefficients, the panel
   states "incomplete" and shows no index run.
4. Switch 2D ↔ 3D under Helix, then under `SAM_UI_VIEWPORT_SHARPDX=1`.
5. Undo/redo each step.
6. Save, close, reopen: identical.
7. AddVent PartF and the Part F assessment: unchanged.
8. Set `SAM_UI_FLOORPLAN_2D=0`: editing is disabled with an explanation.
9. Commit latency is logged.

Each step is recorded as PASS / FAIL / NOT RUN / BLOCKED, separately from the CI results.

## 16. Outstanding engineering decisions (for independent review)

| Id | Decision | Needed by |
|---|---|---|
| E1 | Persistence family and assembly: confirm `IAnalyticalEquipment` in `SAM.Analytical` (M1 evidence). | M1 |
| E2 | Terminal binding: a node Guid, or a cluster relation plus an in-network map; stale-reference handling. | M1 |
| E3 | Tee per-path L_eq and reference planes (provisional in K-Convention §3); tee coefficient form (flow-ratio dependence beyond schema v1's single point). | First tee record; M4 |
| E4 | Default bend R/D per fitting family (pressed, segmented) and whether learners choose it. | M2 |
| E5 | Close-coupling threshold (diameters between fittings) and how it is reported. | M2 |
| E6 | Boundary of the unit: how outdoor-air and exhaust ducts are modelled; how available external pressure is entered. | M4 |
| E7 | Default design limits (velocity per duct class, Pa/m target), configurable, with sources. | M6 |
| E8 | Distribution of the approved fitting library with the application, and its identity hash. | M5 |
| E9 | When to leave the smooth reference for a stated roughness (for example galvanised steel). | Before course content |
| E10 | Whether SAM_UI CI gains a test step for the new UI-free tests. | M3 |
| E11 | Low-Re handling below Re 4 000 (label only, or block the result). | M4 |
| E12 | Crane TP-410 branch-tee gap: diameter ratio 0.8 versus area ratio 0.64 (section 17.6). | M5, before any Crane-derived record |
| E13 | Per source: which friction is inside its coefficient (none, a stated length, or the whole fitting) and how it is reconciled with full-centreline friction plus K_excess (sections 17.3, 17.7). | First tee record; M4 |
| E14 | Where the read-only SAM_Revit export specification lives and who owns its tests (section 17.8). | Before any Revit work |

## 17. Fitting evidence, tee verification and mixed sections (revision 3 amendment)

Source: the owner's proposed plan amendment on issue #7 (2026-12-20), plus a read of CIBSE Guide C (2007) section 4.9
(2026-12-21). **Research and architecture only.** D1-D6, the milestone order and the production-CFD hold are
unchanged; M1 persistence remains first. Revit agreement checks calculation consistency; experimental comparison
assesses physical accuracy; **neither approves a coefficient automatically.** Licensed table values are never copied
into Git (R18).

### 17.1 Where each item lands

| Item | Section | Milestone |
|---|---|---|
| Port cross-sections (circular MVP, rectangular reserved) | 6 | M2, M3 |
| SD5-9 tee arithmetic check | 17.2 | M4 |
| DFDB Lite comparison; friction reconciliation | 17.3 | M4, M5 |
| Completeness rule for the tee case | 17.4 | M4, M5 |
| Coefficient screening | 17.5 | M5 |
| Crane TP-410 gap | 17.6 | M5 (E12) |
| CIBSE Guide C as a candidate source | 17.7 | M5 |
| Read-only SAM_Revit export | 17.8 | Independent |
| Experimental validation plan | 17.9 | Independent |

### 17.2 SD5-9 tee check (arithmetic only)

The owner's check reproduces the 2009 ASHRAE Fundamentals SD5-9 interpolation for a 90° diverging tee. The two-room
case named in issue #7 is a verification example alongside the M10 seven-space apartment.

| Path | Flow | Duct | Provisional K (common-flow reference) | Pressure loss |
|---|---|---|---|---|
| Common | 40 l/s | 125 mm | reference | V_c = 3.2595 m/s, p_v = 6.3958 Pa at ρ = 1.204 kg/m³ |
| Straight | 25 l/s | 125 mm | 0.06152 | 0.3935 Pa |
| Branch | 15 l/s | 100 mm | 1.09966 | 7.0332 Pa (issue #7 states 7.0333; the 0.0001 Pa difference is rounding of the coefficient, not a different method) |

Flow ratios: Q_b/Q_c = 0.375 and V_b/V_c = 0.5859375. The arithmetic in this section was recomputed from the stated
inputs for this revision (awk, same ρ). **The coefficients themselves were not checked against the ASHRAE source in this
revision**; they are the owner's provisional values.

Rules:
- This is an **arithmetic check, not an approved record.** Do not replace the synthetic verification vectors with
  these numbers.
- Keep it apart from case C1, which uses 24/16 l/s (Q_b/Q_c = 0.40, V_b/V_c = 0.625). The SD5-9 check is **supply only**
  and cannot fill either C2 combining path.
- When M4 adds it to the tests, it is labelled as provisional and arithmetic-only, with the source edition in the label.

### 17.3 DFDB Lite comparison and friction reconciliation

- Compare both paths with DFDB Lite and record: edition, internal dimensions, edge profile, reference velocity and
  pressure planes. Do not copy proprietary tables into Git.
- **Reconcile source friction before approval.** Each source states whether its coefficient includes friction over some
  length of the fitting (K-Convention §2 and §3). The comparison must reduce both sides to the project convention:
  full-centreline friction counted once by the network solver, plus K_excess between the fitting's reference planes.
  The conversion is recorded in the record's `source_conversion` (E13).
- A mismatch is a finding, not a reason to adjust either side.

### 17.4 Completeness rule for the tee case

A tee case stays **incomplete** until **both** paths have active approved fitting-record v1 coverage. While incomplete,
the index run, network pressure and damper pressure are suppressed (section 5, D3). Synthetic values stay in tests
only. Provisional numbers (17.2) never fill a path in an engineering result.

### 17.5 Coefficient screening

Correlations, manufacturer records, licensed local datasets and approved CFD predictions pass the **same eligibility
checks** before use. Each candidate keeps: source path, source version, geometry, validity range, pressure convention,
rights, uncertainty and approval state.
- The checks match `samfoam.library.check_use` (`python/samfoam/library.py`): outside the validity range is a finding;
  **no extrapolation and no silent zero fallback**.
- The library identity (hash) is part of the cache key, so a changed library invalidates cached results (section 9).
- The existing C# provider (M5) must give the same decisions as `check_use` on shared fixtures (R9).

### 17.6 Crane TP-410 gap

Crane TP-410 branch-tee data differ by interpretation: diameter ratio 0.8 versus area ratio 0.64 (0.8² = 0.64). The
original Table 2-3 and its footnotes must be checked against the
[publisher errata](https://tp410.com/wp-content/uploads/2022/04/us-errata-document-11-14-13.pdf) and the
[fluids source](https://fluids.readthedocs.io/_modules/fluids/fittings.html#K_branch_diverging_Crane). **Both
interpretations stay unapproved** until then (E12, R17). Neither source was re-read for this revision.

### 17.7 CIBSE Guide C (2007) as a candidate source

The owner supplied CIBSE Guides locally (`Documents/Standards/CIBSE Guides`; machine-local, not in Git). Read for this
revision: Guide C (2007) section 4.9 only. The fitting tables in sections 4.10 and 4.11 and Guide B2 (2016) were
**not** read for values.
- **Stated convention (section 4.9).** Factors are the "extra pressure drop due to the insertion of the component"; the
  pressure drop calculated for a component is added to the pressure drop of the full length of the pipework or
  ducting, **unless otherwise stated**; tee factors are quoted on the velocity pressure of the **combined flow**.
  This is consistent with `K-Convention.md` (excess K, friction once over the full centreline, tee reference on the
  combined-flow velocity). Consistency of the stated text is not approval: every record still needs its own
  `source_conversion` and a check of the table's own notes (K-Convention §2: sources are not assumed to share a
  convention).
- **Size dependence (section 4.9).** The text reports that bend and tee factors depend on diameter, velocity and, for
  rectangular bends, aspect ratio, and that larger tees give smaller factors. This supports the rule that a round
  coefficient is never chosen by hydraulic diameter alone (section 6).
- **Errata.** The Guide C errata sheet records a corrected caption for Table 4.125 (90° swept tees, rectangular,
  diverging flow) and a corrected equation 4.27. Read the errata with any table used.
- **Licence.** Each page says it was supplied by CIBSE for the sole use of the person who downloaded it. Cite edition,
  section and table number only; never commit values. Whether validation-use is allowed is criterion C7a of
  `documentation/Reference-Selection-Criteria.md` and is the owner's reading of the licence.
- **Use.** Guide C remains a candidate source in `Reference-Selection-Criteria.md`; this revision does not select it.
  Candidate tables for the MVP fittings are the circular tees and bends in sections 4.11.2, to be assessed from the
  licensed copy under C1-C7b.

### 17.8 Read-only SAM_Revit export (specification only)

Specify, do not build:
- capture the Revit model version, SI units, air properties, method, geometry, connector IDs, section membership and
  flow;
- read `GetCoefficient` and `GetPressureDrop` per element per section;
- flag ambiguous tee paths;
- reconcile both path losses and the ordered critical sections with the Revit pressure-loss report **before**
  comparing with SAM.

Revit agreement checks calculation consistency only. Where the specification lives is open (E14).

### 17.9 Experimental validation plan

Plan, do not run: use Costa et al., *Edge Effects on the Flow Characteristics in a 90° Tee Junction*.
- Use the **sharp equal-diameter** case near Re 31 000 with a 50/50 split for method development.
- Reserve rounded r/D = 0.1 and the other splits for independent checks.
- Match tap positions and friction corrections; compare both coefficients and velocity profiles; report uncertainty.
- The reducing residential tee is a **separate prediction**, not covered by that experiment.

Production CFD stays on hold (section 1); this plan changes none of that.
