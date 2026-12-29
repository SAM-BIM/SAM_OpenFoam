# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Feasibility prototype (screening only, not library evidence): K of swept duct fittings with OpenFOAM v2606.

Needs numpy, which samfoam itself does not. Normally called by run_fitting_cfd.sh:
  fitting_cfd.py write <case>:<cores>[:<iterations>] ...   write the OpenFOAM case
  fitting_cfd.py bend  <case> ...                          after blockMesh: map the points onto the centreline
  fitting_cfd.py check <case> ...                          after the solve: extract K, write result.json
Cases are written to runs/fitting_feasibility/ (git-ignored).
Mesh: blockMesh makes a straight duct whose z coordinate is the layer index; `bend` then maps the points onto
the real centreline (exact torus for a bend). Half model with a symmetry plane; the expansion is a 5 deg wedge.
Wall-resolved k-omega SST, same schemes and wall BCs as samfoam.straight_pipe.
"""
import json, math, re, sys
from pathlib import Path
import numpy as np
REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "runs" / "fitting_feasibility"
sys.path.insert(0, str(REPO / "python"))
from samfoam import foam                                                       # noqa: E402
from samfoam.physics import AIR_20C, colebrook, friction_velocity, inlet_turbulence  # noqa: E402
from samfoam.straight_pipe import (FV_SCHEMES, FV_SOLUTION, TURBULENCE_PROPERTIES,   # noqa: E402
                                   WALL_BCS, geometric_expansion)
NU, RHO = AIR_20C.nu, AIR_20C.rho
CASES = {
    "expansion":  dict(kind="expansion", D1=0.100, D2=0.125, U=0.040 / (math.pi / 4 * 0.1**2), m=1.0),
    "round_c":    dict(kind="round", D=0.125, R=0.125, U=3.2595, m=1.0),
    "round_f":    dict(kind="round", D=0.125, R=0.125, U=3.2595, m=1.35),
    "rect_c":     dict(kind="rect", W=0.200, H=0.100, R=0.200, U=3.2595, m=1.0),
    "rect_f":     dict(kind="rect", W=0.200, H=0.100, R=0.200, U=3.2595, m=1.35),
}
for _k in ("round_c", "rect_c"):       # scheme sensitivity: second-order k and omega convection
    CASES[_k + "2"] = dict(CASES[_k], so=True)
UP, DOWN = 40.0, 45.0      # straight lengths, hydraulic diameters


def P_SOLVER(text):
    """GAMG with a GaussSeidel smoother needs up to 1000 sweeps on these y+ < 1 cells; PCG + GAMG needs 2-7."""
    new = ("p { solver PCG; preconditioner { preconditioner GAMG; smoother DICGaussSeidel; tolerance 1e-9; relTol 0.01;"
           " nVcycles 1; } tolerance 1e-9; relTol 0.05; }")
    out, n = re.subn(r"p\s*\{\s*solver\s+GAMG;.*?\}", new, text, count=1, flags=re.S)
    assert n == 1
    return out


def even(x): return 2 * max(1, round(x / 2))


def march(first, cap, growth, length):
    """Cell sizes growing from `first` to `cap`, scaled to fill `length`."""
    d, h = [], first
    while sum(d) < length:
        d.append(min(h, cap)); h *= growth
    return np.array(d) * length / sum(d)


def setup(name):
    c = dict(CASES[name]); m = c["m"]
    if c["kind"] == "expansion":
        c["Dh"], c["Leq"] = c["D1"], 0.0
        up, dn = UP * c["D1"], DOWN * c["D2"]
        a = march(8e-4 / m, 0.4 * c["D1"] / m, 1 + 0.08 / m, up)[::-1]
        b = march(8e-4 / m, 0.4 * c["D2"] / m, 1 + 0.06 / m, dn)
        ds, c["n_up"], c["n_bend"] = np.r_[a, b], len(a), 0
    else:
        c["Dh"] = c["D"] if c["kind"] == "round" else 2 * c["W"] * c["H"] / (c["W"] + c["H"])
        c["Leq"] = math.pi / 2 * c["R"]
        nb = round(28 * m); h = c["Leq"] / nb
        a = march(h, 0.7 * c["Dh"] / m, 1 + 0.12 / m, UP * c["Dh"])[::-1]
        b = march(h, 0.7 * c["Dh"] / m, 1 + 0.07 / m, DOWN * c["Dh"])
        ds, c["n_up"], c["n_bend"] = np.r_[a, np.full(nb, h), b], len(a), nb
    c["ds"], c["s"] = ds, np.r_[0, np.cumsum(ds)]
    c["Re"] = c["U"] * c["Dh"] / NU
    c["f_ref"] = colebrook(c["Re"])
    c["h1"] = 2 * 0.75 * NU / friction_velocity(c["U"], c["f_ref"]) / m     # y+ about 0.75 at first cell centre
    return c


def two_sided(L, n, h1):
    g = geometric_expansion(L / 2, n // 2, h1)
    return f"((0.5 0.5 {g:.6g}) (0.5 0.5 {1/g:.6g}))"


def mesh_dict(c):
    m, h1, nz, nu = c["m"], c["h1"], len(c["ds"]), c["n_up"]
    V, B, E, P, blocks = [], [], [], {}, []

    def hexb(ids, n1, n2, n3, g1, g2, k0):
        B.append(f"hex ({' '.join(map(str, ids))}) ({n1} {n2} {n3}) simpleGrading ({g1} {g2} 1)")
        blocks.append((n1 * n2, n3, k0))
    if c["kind"] == "round":
        r = c["D"] / 2; a = 0.4 * r; q = r / math.sqrt(2)
        nc, nr = even(12 * m), round(26 * m)
        g = f"{geometric_expansion(r - a, nr, h1):.6g}"
        p2 = [(-a, 0), (a, 0), (a, a), (-a, a), (-r, 0), (r, 0), (q, q), (-q, q)]
        V = [(x, y, z) for z in (0, nz) for x, y in p2]
        up = lambda f: list(f) + [i + 8 for i in f]
        hexb(up((0, 1, 2, 3)), nc, nc // 2, nz, 1, 1, 0)
        hexb(up((5, 6, 2, 1)), nc // 2, nr, nz, 1, g, 0)
        hexb(up((6, 7, 3, 2)), nc, nr, nz, 1, g, 0)
        hexb(up((7, 4, 0, 3)), nc // 2, nr, nz, 1, g, 0)
        for i, j, t in ((5, 6, 22.5), (6, 7, 90), (7, 4, 157.5)):
            x, y = r * math.cos(math.radians(t)), r * math.sin(math.radians(t))
            E += [f"arc {i} {j} ({x:.10g} {y:.10g} 0)", f"arc {i+8} {j+8} ({x:.10g} {y:.10g} {nz})"]
        ends = [(0, 3, 2, 1), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        P = {"inlet": ("patch", ends), "outlet": ("patch", [tuple(i + 8 for i in f) for f in ends]),
             "wall": ("wall", [(5, 6, 14, 13), (6, 7, 15, 14), (7, 4, 12, 15)]),
             "sym": ("symmetry", [(0, 1, 9, 8), (1, 5, 13, 9), (4, 0, 8, 12)])}
    elif c["kind"] == "rect":
        w, h = c["W"] / 2, c["H"] / 2
        nx, ny = even(38 * m), round(22 * m)
        V = [(x, y, z) for z in (0, nz) for x, y in ((-w, 0), (w, 0), (w, h), (-w, h))]
        hexb(range(8), nx, ny, nz, two_sided(c["W"], nx, h1), f"{1/geometric_expansion(h, ny, h1):.6g}", 0)
        P = {"inlet": ("patch", [(0, 3, 2, 1)]), "outlet": ("patch", [(4, 5, 6, 7)]),
             "wall": ("wall", [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]), "sym": ("symmetry", [(0, 1, 5, 4)])}
    else:   # wedge: x radial, y circumferential
        r1, r2 = c["D1"] / 2, c["D2"] / 2; t = math.radians(2.5); cs, sn = math.cos(t), math.sin(t)
        n1, n2 = round(44 * m), even(40 * m)
        g1 = f"{1/geometric_expansion(r1, n1, h1):.6g}"
        for z in (0, nu, nz):
            V += [(0, 0, z), (r1*cs, -r1*sn, z), (r1*cs, r1*sn, z), (r2*cs, -r2*sn, z), (r2*cs, r2*sn, z)]
        core = lambda k: [k, k+1, k+2, k, k+5, k+6, k+7, k+5]
        hexb(core(0), n1, 1, nu, g1, 1, 0)
        hexb(core(5), n1, 1, nz - nu, g1, 1, nu)
        hexb([6, 8, 9, 7, 11, 13, 14, 12], n2, 1, nz - nu, two_sided(r2 - r1, n2, h1), 1, nu)
        P = {"inlet": ("patch", [(0, 2, 1, 0)]), "outlet": ("patch", [(10, 11, 12, 10), (11, 13, 14, 12)]),
             "wall": ("wall", [(1, 2, 7, 6), (6, 7, 9, 8), (8, 9, 14, 13)]),
             "front": ("wedge", [(0, 1, 6, 5), (5, 6, 11, 10), (6, 8, 13, 11)]),
             "back": ("wedge", [(0, 5, 7, 2), (5, 10, 12, 7), (7, 12, 14, 9)])}
    nl = "\n"
    txt = foam.header("dictionary", "blockMeshDict") + f"""
scale 1;
vertices ( {nl.join(f'({x:.10g} {y:.10g} {z:.10g})' for x, y, z in V)} );
blocks ( {nl.join(B)} );
edges ( {nl.join(E)} );
boundary ( {nl.join(f"{n} {{ type {t}; faces ( {' '.join('(' + ' '.join(map(str, f)) + ')' for f in fs)} ); }}" for n, (t, fs) in P.items())} );
"""
    return txt, P, blocks


def write(name, end=2500, cores=1):
    c = setup(name); d = ROOT / name
    md, patches, blocks = mesh_dict(c)
    write_files(d, md, patches, blocks, c["U"], c["Dh"], (0, 0, 1), end, cores, c.get("so"))
    print(name, "cells", sum(a * n for a, n, _ in blocks), "layers", len(c["ds"]), "Re", round(c["Re"]), "cores", cores)


def write_files(d, md, patches, blocks, U, Dh, axis, end, cores, so=False):
    """Write an OpenFOAM case into folder d; `axis` is the flow direction at the inlet."""
    k, om = inlet_turbulence(U, Dh)
    w = {n: b.format(k=f"{k:.9g}", omega=f"{om:.9g}") for n, b in WALL_BCS["wall_resolved"].items()}
    def fld(cls, n, dims, init, inlet, outlet, wall):
        b = {"inlet": inlet, "outlet": outlet, "wall": wall}
        b.update({p: f"type {t};" for p, (t, _) in patches.items() if p not in b})
        return foam.field(cls, n, dims, init, b)
    io = lambda v: f"type inletOutlet; inletValue uniform {v}; value uniform {v};"
    fx = lambda v: f"type fixedValue; value uniform {v};"
    ks, os_ = f"{k:.9g}", f"{om:.9g}"
    mon = lambda n, patch, op, f: f"""{n} {{ type surfaceFieldValue; libs (fieldFunctionObjects); writeControl timeStep;
 writeInterval 10; log false; writeFields false; regionType patch; name {patch}; operation {op}; fields ({f}); }}"""
    files = {
        "system/blockMeshDict": md,
        "system/controlDict": foam.header("dictionary", "controlDict") + f"""
application simpleFoam; startFrom latestTime; startTime 0; stopAt endTime; endTime {end}; deltaT 1;
writeControl timeStep; writeInterval {end}; purgeWrite 1; writeFormat ascii; writePrecision 10; timeFormat general;
functions {{ {mon('pin', 'inlet', 'areaAverage', 'p')} {mon('qin', 'inlet', 'sum', 'phi')} {mon('qout', 'outlet', 'sum', 'phi')}
yPlus {{ type yPlus; libs (fieldFunctionObjects); writeControl writeTime; }} }}
""",
        "system/fvSchemes": FV_SCHEMES.replace("bounded Gauss upwind", "bounded Gauss limitedLinear 1")
        if so else FV_SCHEMES,
        "system/fvSolution": P_SOLVER(FV_SOLUTION).replace("p               1e-6", "p               5e-6")
                                       .replace("U               1e-7", "U               1e-6")
                                       .replace('"(k|omega)"     1e-7', '"(k|omega)"     1e-6'),
        "system/decomposeParDict": foam.header("dictionary", "decomposeParDict")
        + f"\nnumberOfSubdomains {cores};\nmethod scotch;\n",
        "constant/transportProperties": foam.header("dictionary", "transportProperties")
        + f"\ntransportModel Newtonian;\nnu {NU:.9g};\n",
        "constant/turbulenceProperties": TURBULENCE_PROPERTIES,
        "0/U": fld("volVectorField", "U", "[0 1 -1 0 0 0 0]", "(0 0 0)", fx("(" + " ".join(f"{U * a:.9g}" for a in axis) + ")"), io("(0 0 0)"), "type noSlip;"),
        "0/p": fld("volScalarField", "p", "[0 2 -2 0 0 0 0]", "0", "type zeroGradient;", fx("0"), "type zeroGradient;"),
        "0/k": fld("volScalarField", "k", "[0 2 -2 0 0 0 0]", ks, fx(ks), io(ks), w["k"]),
        "0/omega": fld("volScalarField", "omega", "[0 0 -1 0 0 0 0]", os_, fx(os_), io(os_), w["omega"]),
        "0/nut": fld("volScalarField", "nut", "[0 2 -1 0 0 0 0]", "0", "type calculated; value uniform 0;",
                     "type calculated; value uniform 0;", w["nut"]),
    }
    run = "simpleFoam" if cores == 1 else f"mpirun --bind-to none -np {cores} simpleFoam -parallel"
    files["solve.sh"] = "set -e\ncheckMesh > log.checkMesh 2>&1 || true\n" + \
        ("" if cores == 1 else "decomposePar -force > log.decomposePar 2>&1\n") + f"{run} > log.simpleFoam 2>&1\n" + \
        ("" if cores == 1 else "reconstructPar -latestTime > log.reconstructPar 2>&1\n") + \
        "postProcess -func writeCellVolumes -latestTime > log.vol 2>&1\n"
    for rel, t in files.items():
        p = d / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8", newline="\n")
    (d / "blocks.json").write_text(json.dumps(blocks))


def bend(name):
    """Map layer index -> arc length s -> bent centreline (bend towards +x)."""
    c = setup(name); s1 = c["s"][c["n_up"]]

    def fn(x, y, idx):
        s = c["s"][idx]
        if c["kind"] == "expansion":
            return x, y, s - s1
        R = c["R"]; th = np.clip((s - s1) / R, 0, math.pi / 2); after = np.clip(s - s1 - R * math.pi / 2, 0, None)
        return R - (R - x) * np.cos(th) + after, y, (R - x) * np.sin(th) + np.minimum(s - s1, 0)
    map_points(ROOT / name, fn)


def map_points(d, fn):
    """Move the mesh points of case folder d: (x, y, layer index) -> fn(x, y, index)."""
    f = d / "constant/polyMesh/points"; t = f.read_text()
    i = t.index("\n(\n") + 3; j = t.rindex("\n)")
    P = np.array(t[i:j].replace("(", " ").replace(")", " ").split(), float).reshape(-1, 3)
    x, y = P[:, 0], P[:, 1]; idx = np.rint(P[:, 2]).astype(int)
    assert np.abs(P[:, 2] - idx).max() < 1e-4, "points are not on layers"
    X, Y, Z = fn(x, y, idx)
    f.write_text(t[:i] + "\n".join(f"({a:.12g} {b:.12g} {q:.12g})" for a, b, q in zip(X, Y, Z)) + t[j:], newline="\n")


def internal(path, ncomp):
    t = path.read_text(); m = re.search(r"internalField\s+nonuniform List<\w+>\s*(\d+)\s*\(", t); n = int(m[1])
    e = t.index("\n)", m.end())
    a = np.array(t[m.end():e].replace("(", " ").replace(")", " ").split(), float)
    return a.reshape(n, ncomp) if ncomp > 1 else a


def layers(name):
    c = setup(name); d = ROOT / name
    last = max((p for p in d.iterdir() if re.fullmatch(r"\d+", p.name) and p.name != "0"), key=lambda p: int(p.name))
    V, U, p = internal(last / "V", 1), internal(last / "U", 3), internal(last / "p", 1)
    lay = np.concatenate([k0 + np.repeat(np.arange(n), a) for a, n, k0 in json.loads((d / "blocks.json").read_text())])
    mid = 0.5 * (c["s"][1:] + c["s"][:-1]); s1 = c["s"][c["n_up"]]
    th = np.zeros_like(mid) if c["kind"] == "expansion" else np.clip((mid - s1) / c["R"], 0, math.pi / 2)
    ut = U[:, 0] * np.sin(th)[lay] + U[:, 2] * np.cos(th)[lay]
    n = len(mid); S = lambda q: np.bincount(lay, q, n)
    A = S(V) / c["ds"]; Q = S(ut * V) / c["ds"]; Um = Q / A
    ke = 0.5 * (U**2).sum(1)
    pt = S((p + ke) * ut * V) / S(ut * V)      # total kinematic pressure, flux weighted, per mesh layer
    return dict(c=c, last=int(last.name), x=mid - s1, A=A, Q=Q, Um=Um, pt=pt, ps=S(p * V) / S(V),
                alpha=S(ut**3 * V) / S(V) / Um**3, beta=S(ut**2 * V) / S(V) / Um**2)


def check(name):
    r = layers(name); c = r["c"]; x, pt = r["x"], r["pt"]; d = ROOT / name; Dh = c["Dh"]
    exp = c["kind"] == "expansion"; D2 = c["D2"] if exp else Dh
    Ub = r["Um"][:c["n_up"]].mean(); q = Ub**2 / 2
    w = (x > -15 * Dh) & (x < -3 * Dh); g1, b1 = np.polyfit(x[w], pt[w], 1); f1 = -g1 * Dh / q
    out = {}
    for lo, hi in ((20, 30), (25, 42), (30, 42)):
        v = (x - c["Leq"] > lo * D2) & (x - c["Leq"] < hi * D2); g2, b2 = np.polyfit(x[v], pt[v], 1)
        Kg = (b1 - (g2 * c["Leq"] + b2)) / q
        out[f"{lo}-{hi}D"] = (round(Kg, 4), round(Kg - f1 * c["Leq"] / Dh, 4), round(-g2 * D2 / (r["Um"][-5]**2 / 2), 5))
    mon = np.loadtxt(d / "postProcessing/pin/0/surfaceFieldValue.dat"); lastw = mon[-6:, 1]
    qi, qo = (np.loadtxt(d / f"postProcessing/{m}/0/surfaceFieldValue.dat")[-1, 1] for m in ("qin", "qout"))
    log = (d / "log.simpleFoam").read_text(); cm = (d / "log.checkMesh").read_text()
    yp = np.loadtxt(d / "postProcessing/yPlus/0/yPlus.dat", usecols=(2, 3, 4), ndmin=2)[-1]
    st = (x < 0) | (x > c["Leq"])               # layer areas inside the bend are not corrected for curvature
    res = dict(case=name, cells=int(re.search(r"cells:\s+(\d+)", cm)[1]), mesh_ok="Mesh OK." in cm,
               iterations=r["last"], converged="converged in" in log, time_s=float(re.findall(r"ClockTime = (\d+)", log)[-1]),
               Re=round(c["Re"]), drift_pct_last50=round(100 * np.ptp(lastw) / lastw[-1], 4),
               mass_imbalance_pct=round(100 * abs(qi + qo) / abs(qi), 6), layer_Q_spread_straight_pct=round(100 * np.ptp(r["Q"][st]) / r["Q"][st].mean(), 3),
               yplus_min_max_avg=[round(float(v), 2) for v in yp], f_cfd=round(f1, 5), f_colebrook=round(c["f_ref"], 5),
               f_err_pct=round(100 * (f1 / c["f_ref"] - 1), 2), K_gross_excess_fdown_by_window=out)
    K = out["25-42D"][1]; res["K_excess"] = K
    # Independent route: static pressure jump, area weighted, on the nominal velocity
    v = (x - c["Leq"] > 25 * D2) & (x - c["Leq"] < 42 * D2); qn = c["U"]**2 / 2
    (g3, b3), (g4, b4) = np.polyfit(x[w], r["ps"][w], 1), np.polyfit(x[v], r["ps"][v], 1)
    Ks = (b3 - (g4 * c["Leq"] + b4) + g3 * c["Leq"]) / qn
    if exp: Ks += r["alpha"][c["n_up"] - 8] - r["alpha"][-8] * (c["D1"] / c["D2"])**4
    res["K_excess_from_static_pressure"] = round(Ks, 4); res["dp_local_Pa"] = round(K * q * RHO, 3)
    if exp:
        ar = (c["D1"] / c["D2"])**2; i, j = c["n_up"] - 8, len(x) - 8
        a1, b_1, a2, b_2 = r["alpha"][i], r["beta"][i], r["alpha"][j], r["beta"][j]
        res["borda_carnot_uniform"] = round((1 - ar)**2, 4)
        res["borda_carnot_with_profiles"] = round(a1 - 2 * b_1 * ar + (2 * b_2 - a2) * ar**2, 4)
    (d / "result.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res))


if __name__ == "__main__":
    cmd, names = sys.argv[1], sys.argv[2:]
    for a in names:
        if cmd == "write":
            n, cores, *e = a.split(":"); write(n, cores=int(cores), end=int(e[0]) if e else 2500)
        else:
            {"bend": bend, "check": check}[cmd](a)
