# Duct network reference hand calculations (networks A, B, C)

Purpose: independent reference results for the future ventilation network solver (Phase 0 architecture,
`documentation/Phase0-SAM_UI-Ductwork-Architecture.md`). These calculations were made **without** the samfoam Python
code, with calculator arithmetic (reproducible with the awk script in the appendix). The Python verification vectors
(`python/tests/data/duct_reference_vectors.json`, produced by `samfoam.duct_reference`) are tested against the values
here in `python/tests/test_duct_reference.py`.

> **Test-only coefficients.** Every fitting coefficient below marked *synthetic* is an invented number for checking
> arithmetic and bookkeeping. It has no source, is not an engineering coefficient, and must never enter the fitting
> library, a solver default, the course or a design (owner decision D3). The sudden-expansion value 0.1296 is the
> Borda-Carnot formula (1 - A1/A2)^2 at A1/A2 = 0.64 (the illustrative example record in `library/examples`); here it
> is a test value only.

## Basis

| Item | Value | Source |
| --- | --- | --- |
| Air | 20 °C, ρ = 1.204 kg/m³, ν = 1.516e-5 m²/s | Owner decision D4 (2026-12-20); same as `physics.AIR_20C` and K-Convention §5 |
| Roughness | smooth (ε = 0) | D4 |
| Friction | Darcy-Weisbach Δp = f (L/D) ½ρv², f from Colebrook 1/√f = -2 log10(2.51 / (Re √f)) | MVP plan |
| Local loss | Δp = K_excess ½ρv_ref², friction counted once over the full centreline length | `K-Convention.md` §2 |
| Reference velocity | bend: section; sudden expansion: upstream; tee: combined-flow duct, K per path | `K-Convention.md` §4 |
| Pressure | total pressure, Pa | |
| Required network pressure | index-run loss between the unit spigot and the terminal; **excludes** the unit's internal losses and its outdoor-air and exhaust ducts | Architecture §5 |

Section areas: Ø125 A = π 0.125²/4 = 0.0122718 m²; Ø100 A = 0.0078540 m².

### Colebrook by fixed-point iteration

x = 1/√f, x_{n+1} = -2 log10(2.51 x_n / Re), starting at x_0 = 6.5, iterated until x stops changing in the 6th decimal.

| Case | Re = vD/ν | Iterates x_1 … | 1/√f | f |
| --- | --- | --- | --- | --- |
| Ø125, 40 l/s | 26 875.8 | 6.433548, 6.442473, 6.441269, 6.441431, 6.441410, 6.441413, 6.441412 | 6.441412 | 0.024101 |
| Ø100, 20 l/s | 16 797.4 | 6.025308, 6.091176, 6.081732, 6.083080, 6.082887, 6.082915, 6.082911 | 6.082911 | 0.027026 |
| Ø125, 24 l/s | 16 125.5 | 5.989850, 6.060845, 6.050611, 6.052078, 6.051868, 6.051898, 6.051894 | 6.051894 | 0.027303 |
| Ø125, 20 l/s and Ø100, 16 l/s | 13 437.9 | 5.831488, 5.925756, 5.911827, 5.913871, 5.913571, 5.913615, 5.913608, 5.913609 | 5.913609 | 0.028595 |

(Re depends on Q/D only, so Ø125 at 20 l/s and Ø100 at 16 l/s have the same Re and f.)

### Section properties used

| Section | Q [l/s] | v [m/s] | Re | f | q = ½ρv² [Pa] | R = f q / D [Pa/m] |
| --- | --- | --- | --- | --- | --- | --- |
| Ø125 | 40 | 3.25949 | 26 875.8 | 0.024101 | 6.39583 | 1.23317 |
| Ø125 | 24 | 1.95570 | 16 125.5 | 0.027303 | 2.30250 | 0.50293 |
| Ø125 | 20 | 1.62975 | 13 437.9 | 0.028595 | 1.59896 | 0.36578 |
| Ø100 | 20 | 2.54648 | 16 797.4 | 0.027026 | 3.90370 | 1.05500 |
| Ø100 | 16 | 2.03718 | 13 437.9 | 0.028595 | 2.49837 | 0.71442 |

Check (Ø125, 40 l/s): v = 0.040 / 0.0122718 = 3.25949; Re = 3.25949 × 0.125 / 1.516e-5 = 26 875.8;
q = 0.5 × 1.204 × 3.25949² = 6.39583; R = 0.024101 × 6.39583 / 0.125 = 1.23317. These agree with K-Convention §5
(Re 26 876, f 0.02410, 6.40 Pa).

## Network A: straight run and the K-convention regressions (supply, 40 l/s)

**A1.** Unit → 6.0 m Ø125 → terminal T (40 l/s). Δp = R L = 1.23317 × 6.0 = **7.39905 Pa**. Index run T; required
network pressure 7.39905 Pa; damper Δp at T = 0.

**A2. Coincident reference planes.** The same run split at a straight node N into 3.0 m + 3.0 m (same diameter,
collinear). The node's two reference planes coincide in an unchanged straight duct, so K = 0:
3.69952 + 0 + 3.69952 = **7.39905 Pa**, identical to A1. *This is the only case where "zero length" implies K = 0;
see B1 for a zero-length fitting with a real loss.*

**A3. Finite straight segment treated as a fitting** (K-Convention regression case 2). Run 4.0 m + 2.0 m with a
"fitting" F whose own length is L_eq = 1.0 m of the same straight duct; that metre stays inside the duct length.
K_gross = f L/D = 0.024101 × 8 = **0.192809**; K_excess = 0. Δp = 4.93270 + 0 + 2.46635 = **7.39905 Pa**, identical to A1.

## Network B: bend with tangent trimming, and a zero-length sudden expansion (supply, 20 l/s)

Unit → s1 (Ø100, drawn 2.0 m) → 90° bend V, R/D = 1 → s2 (Ø100, drawn 1.5 m) → sudden expansion X to Ø125 →
s3 (Ø125, 1.0 m) → terminal T (20 l/s). "Drawn" lengths run vertex to vertex.

**Geometry (tangent trimming).** Centreline radius R_c = (R/D) D = 0.100 m. Each leg is trimmed by
R_c tan(θ/2) = 0.100 × tan 45° = **0.100 m** and the arc R_c θ = 0.100 × π/2 = 0.157080 m is added (half to each leg):

| Segment | Drawn [m] | Trim [m] | Half arc [m] | Centreline [m] |
| --- | --- | --- | --- | --- |
| s1 | 2.000 | 0.100 | 0.078540 | 1.978540 |
| s2 | 1.500 | 0.100 | 0.078540 | 1.478540 |
| s3 | 1.000 | 0 | 0 | 1.000000 |

Ø100 centreline total 3.457080 m (drawn 3.5 m). The sudden expansion has zero length (its tangent planes coincide).

| Element | Calculation | Δp [Pa] |
| --- | --- | --- |
| s1 friction | 1.05500 × 1.978540 | 2.08737 |
| Bend V, K_excess 0.20 *(synthetic)*, section q | 0.20 × 3.90370 | 0.78074 |
| s2 friction | 1.05500 × 1.478540 | 1.55986 |
| Expansion X, K 0.1296 *(test value)*, upstream q (Ø100) | 0.1296 × 3.90370 | 0.50592 |
| s3 friction | 0.36578 × 1.0 | 0.36578 |
| **Path U → T** | | **5.29967** |

The expansion shows that zero length does not mean zero loss: 0.506 Pa over zero length.

**B2. Overlapping fittings (invalid).** The same network with s1 drawn 0.05 m: the bend needs a 0.100 m trim on s1,
which does not fit. The fittings overlap, so the network is **invalid** and no numbers are produced.

## Network C: tee, index run, damper pressure; supply and extract (40 l/s per side)

Unit → s_main (Ø125, 3.0 m) → tee J → straight: Ø125, 4.0 m → terminal 1 (24 l/s); branch: Ø100, 2.0 m →
terminal 2 (16 l/s). The tee legs have zero length (tee L_eq is provisional, K-Convention §3). Tee K is per path on
the **combined-flow** velocity, q_c = 6.39583 Pa (Ø125, 40 l/s).

Friction: s_main 1.23317 × 3.0 = 3.69952; straight leg 0.50293 × 4.0 = 2.01172; branch leg 0.71442 × 2.0 = 1.42883 Pa.

**C1. Supply, dividing tee:** K_straight = 0.04 and K_branch = 0.90 *(synthetic)*.

| Path | main | tee | leg | Total [Pa] |
| --- | --- | --- | --- | --- |
| S1 (straight) | 3.69952 | 0.04 × 6.39583 = 0.25583 | 2.01172 | 5.96707 |
| S2 (branch) | 3.69952 | 0.90 × 6.39583 = 5.75624 | 1.42883 | **10.88460** |

Index run **S2**; required network pressure at the supply spigot **10.88460 Pa**; damper Δp: S1 = 10.88460 - 5.96707 =
**4.91753 Pa**, S2 = 0.

**C2. Extract, combining tee:** same geometry and flows; K_straight = 0.35 and K_branch = 0.25 *(synthetic)*.

| Path | main | tee | leg | Total [Pa] |
| --- | --- | --- | --- | --- |
| E1 (straight) | 3.69952 | 0.35 × 6.39583 = 2.23854 | 2.01172 | **7.94978** |
| E2 (branch) | 3.69952 | 0.25 × 6.39583 = 1.59896 | 1.42883 | 6.72731 |

Index run **E1**; required network pressure (suction) at the extract spigot **7.94978 Pa**; damper Δp: E2 =
**1.22247 Pa**, E1 = 0. The supply and extract index runs are on different paths and are worked out independently.
The unit must provide each side's requirement plus its own internal losses (not part of the network).

**C3. Supply with the tee branch coefficient missing: incomplete.** Known contributions: S1 = 5.96707 Pa (complete);
S2 known part = 3.69952 + 1.42883 = 5.12835 Pa plus an unknown tee loss. Because the missing K could make S2 larger
or smaller than S1, **no index run, required pressure or damper pressure is stated.**

**C4. Loop: invalid.** C1 with an extra Ø100 duct between the two terminals is not a tree. No numbers.

**C5. Extract with terminal E2's duty not established (null, which is not zero): incomplete.** The flows in the tee and
the main are unknown. Only E1's own leg is known (2.01172 Pa). No index run or pressures.

## Summary of reference results

| Network | Status | Index | Required network pressure [Pa] | Damper Δp [Pa] |
| --- | --- | --- | --- | --- |
| A1, A2, A3 | complete | T | 7.39905 | T 0 |
| B1 | complete | T | 5.29967 | T 0 |
| B2 | invalid | - | - | - |
| C1 supply | complete | S2 | 10.88460 | S1 4.91753 |
| C2 extract | complete | E1 | 7.94978 | E2 1.22247 |
| C3 | incomplete | not stated | not stated | not stated |
| C4 | invalid | - | - | - |
| C5 | incomplete | not stated | not stated | not stated |

## Appendix: independent arithmetic (awk, no samfoam)

Run with `awk -f hand.awk` (any POSIX awk). This is how the numbers above were produced.

```awk
function log10(x){return log(x)/log(10)}
function colebrook(Re,  x,i){x=6.5; for(i=0;i<60;i++) x=-2*log10(2.51*x/Re); return 1/(x*x)}
function sec(Q,D,  A,v,Re,f,q){A=PI/4*D*D; v=Q/A; Re=v*D/NU; f=colebrook(Re); q=0.5*RHO*v*v;
  printf "Q=%.3f D=%.3f v=%.5f Re=%.1f f=%.6f q=%.5f R=%.5f\n",Q,D,v,Re,f,q,f/D*q; QD=q; return f/D*q}
BEGIN{PI=atan2(0,-1); RHO=1.204; NU=1.516e-5
  R=sec(0.040,0.125); printf "A1=%.5f\n", 6*R
  R1=sec(0.020,0.100); q1=QD; R3=sec(0.020,0.125); Lc=3.5-0.2+PI*0.1/2
  printf "B1=%.5f\n", R1*Lc+0.20*q1+0.1296*q1+R3*1.0
  Rm=sec(0.040,0.125); qc=QD; Rs=sec(0.024,0.125); Rb=sec(0.016,0.100)
  printf "S1=%.5f S2=%.5f\n", 3*Rm+0.04*qc+4*Rs, 3*Rm+0.90*qc+2*Rb
  printf "E1=%.5f E2=%.5f\n", 3*Rm+0.35*qc+4*Rs, 3*Rm+0.25*qc+2*Rb }
```
