# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Prototype (screening only): pressure loss of a whole drawn duct network by CFD, for comparison with hand calculations.

  network_cfd.py run <case>:<mesh level>:<cores>[:<iterations>[:<start level>]] ...   drawing -> mesh -> solve -> result.json
  network_cfd.py mesh <case>:<mesh level>:<cores> ...   stop after checkMesh
  network_cfd.py check <case>:<mesh level> ...          read the results again
  network_cfd.py bend                                   loss of the R/D = 1 bend against measurements: bend.json and .png
  network_cfd.py compare <mesh level> ...               hand calculation against CFD for A1 and B1: comparison.json and .png

All cases given run together. <start level>: begin from the finished result on that mesh, which saves iterations.
Cases are listed in CASES; the drawings are in drawings/. Needs Docker and numpy. Output: runs/network_cfd/ (git-ignored).
One continuous half-model O-grid follows the drawn centreline, with an extra ring of cells after each sudden expansion.
Straight duct is added before the unit point (developed flow, as the hand calculation assumes) and after the terminal
point (outlet away from the network); neither is counted. Schemes, wall treatment and solver as in fitting_cfd.py.
Not supported, and refused: tees, reducers, bends that do not all lie in one plane, extract networks.
"""
import json, math, re, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import numpy as np
import fitting_cfd as fc
import drawn_network as dn
from samfoam import foam
from samfoam.physics import colebrook, friction_velocity
from samfoam.straight_pipe import geometric_expansion

ROOT = fc.REPO / "runs" / "network_cfd"
CENTRES = "postProcess -func writeCellCentres -latestTime > log.centres 2>&1"
DEFAULT = dict(up=40.0, down=10.0, yplus=0.6)   # added duct before and after [diameters]; first-cell y+ at level 1
CASES = {
    "A1": {}, "B1": {}, "B1-bend-alone": {}, "B1-expansion-alone": {},
    "PR10-round-elbow": dict(up=0.0, down=0.0, yplus=0.75),    # the duct lengths and wall cell of round_c in PR 10
    "elbow-Re50000": dict(up=0.0, down=0.0, yplus=0.75), "elbow-Re100000": dict(up=0.0, down=0.0, yplus=0.75),
}
# Turbulence models other than k-omega SST, all resolved to the wall: extra fields as (class, dimensions, start value, wall)
LOW_RE_EPS = "type epsilonWallFunction; lowReCorrection true; value uniform {eps};"
MODELS = {
    "LaunderSharmaKE": dict(epsilon=("volScalarField", "[0 2 -3 0 0 0 0]", "{eps}", "type fixedValue; value uniform 1e-12;")),
    "kEpsilonPhitF": dict(epsilon=("volScalarField", "[0 2 -3 0 0 0 0]", "{eps}", LOW_RE_EPS),
                          phit=("volScalarField", "[0 0 0 0 0 0 0]", "0.66", "type fixedValue; value uniform 1e-10;"),
                          f=("volScalarField", "[0 0 -1 0 0 0 0]", "1", "type fixedValue; value uniform 0;")),
}
for _c in ("PR10-round-elbow", "B1-bend-alone", "elbow-Re100000"):
    for _m in MODELS:
        CASES[f"{_c}+{_m}"] = dict(CASES[_c], drawing=_c, model=_m)


class NotSupported(ValueError):
    """The drawing is valid but this prototype cannot mesh it."""


def unit(v): return np.asarray(v, float) / np.linalg.norm(v)


def centreline(drawing, up, down):
    """Path from inlet to outlet: list of straight/bend pieces, expansion positions and named planes (arc length s)."""
    hand = dn.calculate(drawing, next(iter(drawing.get("coefficients", {"": 0}))))
    if hand["status"] != "complete":
        raise dn.DrawingError(f"{drawing['id']}: {hand['status']}: {'; '.join(hand['findings'])}")
    if drawing["direction"] != "supply" or drawing["roughness_m"]:
        raise NotSupported("only smooth supply networks")
    if (drawing["fluid"]["rho"], drawing["fluid"]["nu"]) != (fc.RHO, fc.NU):
        raise NotSupported("only the standard air properties")
    pts = {p["id"]: p for p in drawing["points"]}
    bad = sorted({p["kind"] for p in pts.values()} - {"unit", "terminal", "straight", "bend", "sudden_expansion"})
    if bad:
        raise NotSupported(f"cannot mesh: {', '.join(bad)}")
    here = next(k for k, p in pts.items() if p["kind"] == "unit"); chain, used = [], set()
    while pts[here]["kind"] != "terminal":
        d = next(d for d in drawing["ducts"] if d["id"] not in used and here in (d["from"], d["to"]))
        used.add(d["id"]); far = d["to"] if d["from"] == here else d["from"]
        chain.append((here, far, d["diameter_m"])); here = far
    X = {k: np.array(p["xyz"], float) for k, p in pts.items()}
    T = [unit(X[b] - X[a]) for a, b, _ in chain]
    normals = [np.cross(T[i], T[i+1]) for i, (_, b, _) in enumerate(chain[:-1]) if pts[b]["kind"] == "bend"]
    B = unit(normals[0]) if normals else unit(np.cross(T[0], np.eye(3)[np.argmin(np.abs(T[0]))]))
    if any(np.linalg.norm(np.cross(unit(n), B)) > 1e-6 for n in normals):
        raise NotSupported("the bends are not all in one plane")
    D1, D2 = chain[0][2], chain[-1][2]
    pieces, planes, expansions = [], {}, []
    s, at = 0.0, X[chain[0][0]] - up * D1 * T[0]

    def straight(length, t):
        nonlocal s, at
        if length > 1e-9:
            pieces.append(dict(kind="straight", s0=s, length=length, at=at, T=t)); s += length; at = at + length * t
    straight(up * D1, T[0]); planes[chain[0][0]] = s
    for i, (a, b, D) in enumerate(chain):
        cut = [0.0, 0.0]
        for j, (k, m) in enumerate(((a, i - 1), (b, i))):
            if pts[k]["kind"] == "bend":
                cut[j] = pts[k]["r_over_d"] * D * math.tan(math.acos(np.clip(T[m] @ T[m+1], -1, 1)) / 2)
        straight(np.linalg.norm(X[b] - X[a]) - sum(cut), T[i])
        if pts[b]["kind"] == "bend":
            R, th = pts[b]["r_over_d"] * D, math.acos(np.clip(T[i] @ T[i+1], -1, 1))
            sign = float(np.sign(np.cross(T[i], T[i+1]) @ B)); n = sign * np.cross(B, T[i])
            planes[b + " in"] = s
            pieces.append(dict(kind="bend", s0=s, length=R * th, at=at, T=T[i], n=n, sign=sign, R=R)); s += R * th
            at = at + R * math.sin(th) * T[i] + R * (1 - math.cos(th)) * n; planes[b + " out"] = s
        else:
            planes[b] = s
        if pts[b]["kind"] == "sudden_expansion":
            expansions.append((s, chain[i+1][2]))
    straight(down * D2, T[-1])
    flow = next(p["flow_lps"] for p in pts.values() if p["kind"] == "terminal") / 1000
    return dict(pieces=pieces, planes=planes, expansions=expansions, B=B, D=D1, Dout=D2, flow=flow, length=s, hand=hand)


def two_ended(L, left, right, cap):
    """Cell sizes for a straight of length L. left/right: (first cell, growth), or None at an open end."""
    if left is None and right is None:
        n = math.ceil(L / cap); return np.full(n, L / n)
    if left is None:
        return fc.march(right[0], cap, right[1], L)[::-1]
    if right is None:
        return fc.march(left[0], cap, left[1], L)
    a, b, (h, g), (k, q) = [], [], left, right
    while sum(a) + sum(b) < L:
        if h <= k: a.append(min(h, cap)); h *= g
        else: b.append(min(k, cap)); k *= q
    d = np.array(a + b[::-1]); return d * L / d.sum()


def setup(name, m):
    o = {**DEFAULT, **CASES[name]}
    c = centreline(dn.load(o.get("drawing", name)), o["up"], o["down"]); c["m"] = m
    D = c["D"]; c["U"] = c["flow"] / (math.pi / 4 * D * D); c["Re"] = c["U"] * D / fc.NU
    c["h1"] = 2 * o["yplus"] * fc.NU / friction_velocity(c["U"], colebrook(c["Re"])) / m
    # Features along s: (start, end, cell sizes inside, first cell and growth on each side)
    feat = []
    for p in c["pieces"]:
        if p["kind"] == "bend":
            n = max(4, round(28 * m * p["length"] / p["R"] / (math.pi / 2))); h = p["length"] / n
            feat.append((p["s0"], p["s0"] + p["length"], np.full(n, h), (h, 1 + 0.12 / m), (h, 1 + 0.07 / m), False))
    for s, _ in c["expansions"]:
        feat.append((s, s, np.zeros(0), (c["h1"], 1 + 0.15 / m), (c["h1"], 1 + 0.08 / m), True))
    feat.sort(key=lambda f: f[0])
    ds, start, left, steps = [], 0.0, None, []
    for a, b, inside, before, after, step in feat + [(c["length"], c["length"], np.zeros(0), None, None, False)]:
        if a - start > 1e-9:
            wide = c["D"] if not c["expansions"] or a <= c["expansions"][0][0] + 1e-9 else c["Dout"]
            ds.append(two_ended(a - start, left, before, 0.7 * wide / m))
        if step: steps.append(sum(map(len, ds)))
        ds.append(inside); start, left = b, after
    c["ds"] = np.concatenate(ds); c["s"] = np.r_[0, np.cumsum(c["ds"])]
    c["radii"], c["levels"] = [D / 2] + [d / 2 for _, d in c["expansions"]], [0] + steps + [len(c["ds"])]
    return c


def mesh_dict(c):
    """Straight O-grid with z = layer index. Rings: 0 core square, 1 first duct wall, 2.. one per expansion."""
    m, h1, radii, levels = c["m"], c["h1"], c["radii"], c["levels"]
    a, q = 0.4 * radii[0], 1 / math.sqrt(2)
    nc, nr, n2 = fc.even(12 * m), round(26 * m), fc.even(30 * m)
    ring = [[(-a, 0), (a, 0), (a, a), (-a, a)]] + [[(-r, 0), (r, 0), (r*q, r*q), (-r*q, r*q)] for r in radii]
    V, ids, B, E, blocks = [], {}, [], [], []

    def v(k, i, lev):
        if (k, i, lev) not in ids:
            ids[k, i, lev] = len(V); V.append((*ring[k][i], levels[lev]))
        return ids[k, i, lev]

    def hexb(corners, lev, n1, n2_, g):
        n = levels[lev+1] - levels[lev]
        B.append(f"hex ({' '.join(str(v(k, i, l)) for l in (lev, lev + 1) for k, i in corners)}) ({n1} {n2_} {n})"
                 f" simpleGrading (1 {g} 1)")
        blocks.append((n1 * n2_, n, levels[lev]))
    sides = ((1, 2, nc // 2, 22.5), (2, 3, nc, 90), (3, 0, nc // 2, 157.5))
    ends, wall, sym = {0: [], len(levels) - 1: []}, [], []
    for lev in range(len(levels) - 1):
        hexb([(0, 0), (0, 1), (0, 2), (0, 3)], lev, nc, nc // 2, 1)
        sym.append([v(0, 0, lev), v(0, 1, lev), v(0, 1, lev + 1), v(0, 0, lev + 1)])
        faces = [[(0, 0), (0, 1), (0, 2), (0, 3)]]
        for k in range(1, lev + 2):                       # rings present at this level
            g = f"{geometric_expansion(radii[0] - a, nr, h1):.6g}" if k == 1 else fc.two_sided(radii[k-1] - radii[k-2], n2, h1)
            for i, j, n, _ in sides:
                hexb([(k, i), (k, j), (k-1, j), (k-1, i)], lev, n, nr if k == 1 else n2, g)
                f = [(k, i), (k, j), (k-1, j), (k-1, i)]; faces.append(f)
                if k == lev + 1 and lev > 0: wall.append([v(*x, lev) for x in f])          # step face
                if k == lev + 1: wall.append([v(k, i, lev), v(k, j, lev), v(k, j, lev+1), v(k, i, lev+1)])
            for i in (0, 1):
                sym.append([v(k-1, i, lev), v(k, i, lev), v(k, i, lev+1), v(k-1, i, lev+1)])
        for l in ends:
            if l == lev or l == lev + 1: ends[l] += [[v(*x, l) for x in f] for f in faces]
    for (k, i, lev), n in list(ids.items()):
        for i1, j1, _, t in sides:
            if k and i == i1 and (k, j1, lev) in ids:
                r, t = radii[k-1], math.radians(t)
                E.append(f"arc {n} {ids[k, j1, lev]} ({r*math.cos(t):.10g} {r*math.sin(t):.10g} {levels[lev]})")
    P = {"inlet": ("patch", ends[0]), "outlet": ("patch", ends[len(levels) - 1]), "wall": ("wall", wall), "sym": ("symmetry", sym)}
    nl = "\n"
    txt = foam.header("dictionary", "blockMeshDict") + f"""
scale 1;
vertices ( {nl.join(f'({x:.10g} {y:.10g} {z:.10g})' for x, y, z in V)} );
blocks ( {nl.join(B)} );
edges ( {nl.join(E)} );
boundary ( {nl.join(f"{n} {{ type {t}; faces ( {' '.join('(' + ' '.join(map(str, f)) + ')' for f in fs)} ); }}" for n, (t, fs) in P.items())} );
"""
    return txt, P, blocks


def frame(c, s):
    """Centreline point, tangent and in-plane normal at arc lengths s."""
    s = np.atleast_1d(s); C, T = np.zeros((len(s), 3)), np.zeros((len(s), 3))
    which = np.clip(np.searchsorted([p["s0"] for p in c["pieces"]], s, side="right") - 1, 0, None)
    for i, p in enumerate(c["pieces"]):
        w = which == i; e = (s[w] - p["s0"])[:, None]
        if p["kind"] == "straight":
            C[w], T[w] = p["at"] + e * p["T"], p["T"]
        else:
            th = e / p["R"]
            C[w] = p["at"] + p["R"] * (np.sin(th) * p["T"] + (1 - np.cos(th)) * p["n"])
            T[w] = np.cos(th) * p["T"] + np.sin(th) * p["n"]
    return C, T, np.cross(c["B"], T)


def folder(name, m): return ROOT / f"{name}_m{m:g}"


def use_model(d, model, k, omega):
    """Change a written k-omega SST case to another turbulence model."""
    v = dict(eps=f"{0.09 * k * omega:.9g}", k23=f"{2 * k / 3:.9g}")
    for n, (cls, dims, start, wall) in MODELS[model].items():
        s = start.format(**v)
        b = {"inlet": "type zeroGradient;" if n == "f" else f"type fixedValue; value uniform {s};",
             "outlet": "type zeroGradient;", "wall": wall.format(**v), "sym": "type symmetry;"}
        (d / "0" / n).write_text(foam.field(cls, n, dims, s, b), encoding="utf-8", newline="\n")
    (d / "0/omega").unlink()
    k_file = d / "0/k"                        # some of these models divide by k at the wall
    k_file.write_text(k_file.read_text(encoding="utf-8").replace("value uniform 0;", "value uniform 1e-12;"), encoding="utf-8", newline="\n")

    def change(rel, pairs):
        p = d / rel; t = p.read_text(encoding="utf-8")
        for a, b in pairs:
            assert t.count(a) >= 1, (rel, a); t = t.replace(a, b)
        p.write_text(t, encoding="utf-8", newline="\n")
    up = "bounded Gauss upwind;"
    change("constant/turbulenceProperties", [("kOmegaSST", model)])
    change("system/fvSchemes", [("div(phi,omega)  " + up, f"div(phi,epsilon) {up} div(phi,phit) {up} div(phi,R) {up} div(R) Gauss linear;"
                                 " div((nu*dev2(T(grad(U))))) Gauss linear;")])
    change("system/fvSolution", [("(U|k|omega)", "(U|k|epsilon|phit|f|R)"), ("(k|omega)", "(k|epsilon|phit|f|R)")])


def prepare(name, m, cores, end):
    c = setup(name, m); d = folder(name, m)
    if d.exists(): shutil.rmtree(d)                       # generated output of an earlier run of this case
    md, patches, blocks = mesh_dict(c)
    fc.write_files(d, md, patches, blocks, c["U"], c["D"], frame(c, 0.0)[1][0], end, cores)
    if CASES[name].get("model"):
        use_model(d, CASES[name]["model"], *fc.inlet_turbulence(c["U"], c["D"]))
    foam.run_script(d, "blockMesh > log.blockMesh 2>&1")

    def fn(x, y, idx):
        C, _, N = frame(c, c["s"][idx]); return (C + x[:, None] * N + y[:, None] * c["B"]).T
    fc.map_points(d, fn)
    foam.run_script(d, "checkMesh > log.checkMesh 2>&1")
    log = (d / "log.checkMesh").read_text()
    print(name, m, "cells", sum(a * n for a, n, _ in blocks), "layers", len(c["ds"]), "Re", round(c["Re"]),
          re.findall(r"Mesh OK\.|Failed \d+ mesh checks", log), flush=True)


def last_time(d):
    return max((p for p in d.iterdir() if re.fullmatch(r"\d+", p.name) and p.name != "0"), key=lambda p: int(p.name))


EXPORT = Lock()      # several model cases may start from the same run at the same time


def start_from_sst(name, m):
    """Start a model case from the finished k-omega SST run on the same mesh: cell values only, wall values stay."""
    base = folder(name.split("+")[0], m); d = folder(name, m)
    # The colon in the field names written by OpenFOAM is not a legal file name on Windows: rename inside the container
    with EXPORT:
        if not (last_time(base) / "sst_epsilon").exists():
            foam.run_script(base, "simpleFoam -postProcess -func 'turbulenceFields(R,epsilon)' -latestTime > log.turbulenceFields 2>&1"
                            " && for f in [1-9]*/turbulenceProperties:*; do mv $f ${f%turbulenceProperties:*}sst_${f##*:}; done")
    cells = r"internalField\s+(uniform\s+[^;]+|nonuniform.*?\n\))\s*;"
    for n in ("U", "p", "k", "nut", "epsilon", "R"):
        src = last_time(base) / (n if n not in ("epsilon", "R") else f"sst_{n}")
        f = d / "0" / n
        if f.exists():
            new = re.search(cells, src.read_text(encoding="utf-8"), re.S)[0]
            f.write_text(re.sub(cells, lambda _: new, f.read_text(encoding="utf-8"), count=1, flags=re.S), encoding="utf-8", newline="\n")


def solve(name, m, cores, start=None):
    """Solve; `start` is the mesh level of a finished k-omega SST run whose result is used as the starting field.
    For another turbulence model give the same mesh level: it then starts from the k-omega SST run on that mesh."""
    d, first = folder(name, m), ""
    if "+" in name and start == m:
        start_from_sst(name, m)
    elif start is not None:
        first = (f"cd {d.name} && mapFields ../{folder(name, start).name} -consistent -sourceTime latestTime"
                 " > log.mapFields 2>&1 && rm -f 0/C 0/Cx 0/Cy 0/Cz 0/V 0/yPlus && ")
        d = ROOT
    foam.run_script(d, first + "bash solve.sh && " + CENTRES, shm_size="2g")


def layers(name, m):
    """Flux-weighted total pressure [Pa] and friction data per mesh layer."""
    c = setup(name, m); d = folder(name, m)
    last = last_time(d)
    V, U, p = fc.internal(last / "V", 1), fc.internal(last / "U", 3), fc.internal(last / "p", 1)
    lay = np.concatenate([k0 + np.repeat(np.arange(n), a) for a, n, k0 in json.loads((d / "blocks.json").read_text())])
    mid = 0.5 * (c["s"][1:] + c["s"][:-1]); n = len(mid); S = lambda q: np.bincount(lay, q, n)
    C, T, N = frame(c, mid)
    # Section area of a cell = volume / its own length; in a bend the length depends on the distance from the centreline
    curve = np.zeros(n)
    for b in (b for b in c["pieces"] if b["kind"] == "bend"):
        curve[(mid > b["s0"]) & (mid < b["s0"] + b["length"])] = b["sign"] / b["R"]
    offset = ((fc.internal(last / "C", 3) - C[lay]) * N[lay]).sum(1)
    V = V / (1 - curve[lay] * offset)
    flux = (U * T[lay]).sum(1) * V
    pt = S((p + 0.5 * (U**2).sum(1)) * flux) / S(flux)
    return c, int(last.name), mid, pt * fc.RHO, S(flux) / S(V)


def check(name, m):
    c, last, x, pt, um = layers(name, m); d = folder(name, m); P = c["planes"]
    at = {k: float(np.interp(s, x, pt)) for k, s in P.items()}; names = list(P)
    log = (d / "log.simpleFoam").read_text(); cm = (d / "log.checkMesh").read_text()
    mon = np.loadtxt(d / "postProcessing/pin/0/surfaceFieldValue.dat")[:, 1]          # every 10 iterations
    qi, qo = (np.loadtxt(d / f"postProcessing/{q}/0/surfaceFieldValue.dat")[-1, 1] for q in ("qin", "qout"))
    yp = np.loadtxt(d / "postProcessing/yPlus/0/yPlus.dat", usecols=(2, 3, 4), ndmin=2)[-1]
    D, D2, q = c["D"], c["Dout"], fc.RHO * c["U"]**2 / 2; q2 = q * (D / D2)**4
    feats = [(p["s0"], p["s0"] + p["length"]) for p in c["pieces"] if p["kind"] == "bend"] + [(s, s) for s, _ in c["expansions"]]
    a, b = (min(f[0] for f in feats), max(f[1] for f in feats)) if feats else (c["length"], c["length"])
    w = (x > a - 15 * D) & (x < a - 3 * D) if feats else (x > P[names[0]]) & (x < P[names[-1]])
    g1, b1 = np.polyfit(x[w], pt[w], 1); f1 = -g1 * D / q
    res = dict(case=name, mesh_level=m, cells=int(re.search(r"cells:\s+(\d+)", cm)[1]), mesh_ok="Mesh OK." in cm,
               iterations=last, converged="converged in" in log, time_s=float(re.findall(r"ClockTime = (\d+)", log)[-1]),
               Re=round(c["Re"], 1), drift_pct_last50=round(100 * np.ptp(mon[-6:]) / mon[-1], 5),
               swing_pct_last1000=round(100 * np.ptp(mon[-101:]) / mon[-1], 3) if last > 1500 else None,
               mass_imbalance_pct=round(100 * abs(qi + qo) / abs(qi), 6), yplus_min_max_avg=[round(float(v), 3) for v in yp],
               loss_Pa=round(at[names[0]] - at[names[-1]], 5),
               plane_total_pressure_Pa={k: round(at[k] - at[names[-1]], 5) for k in names},
               f_cfd_first_duct=round(f1, 6), f_colebrook_first_duct=round(colebrook(c["Re"]), 6))
    v = (x > b + 25 * D2) & (x < b + 42 * D2)
    if len(feats) == 1 and v.sum() > 3 and x[-1] > b + 42 * D2:              # a fitting on its own: K as in fitting_cfd.py
        g2, b2 = np.polyfit(x[v], pt[v], 1)
        Kg = (b1 + g1 * a - (g2 * b + b2)) / q
        res["K_gross"], res["K_excess"] = round(Kg, 4), round(Kg - f1 * (b - a) / D, 4)
        res["f_cfd_last_duct"] = round(-g2 * D2 / q2, 6)
    (d / "result.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res), flush=True)
    return res


def hand_profile(c, result):
    """Hand calculation along the centreline: loss from the unit point to s, as (s, loss) corner points."""
    grad = {round(r["diameter_m"], 6): r["gradient_pa_per_m"] for r in result["segments"]}
    jump = {f["node"]: f["dp_pa"] for f in result["fittings"]}; P = c["planes"]; names = list(P)
    D, wide, s0, loss, out = c["D"], dict(c["expansions"]), P[names[0]], 0.0, [(P[names[0]], 0.0)]
    events = sorted([((P[k + " in"] + P[k + " out"]) / 2 if k + " in" in P else P[k], k) for k in jump] + [(P[names[-1]], None)])
    for s, k in events:
        loss += grad[round(D, 6)] * (s - s0); out.append((s, loss)); s0 = s
        if k:
            loss += jump[k]; out.append((s, loss)); D = wide.get(s, D)
    return np.array(out)


def compare(levels):
    """Hand calculation (published and reference coefficients) against the CFD of the whole network."""
    out, read = {}, lambda n, m: json.loads((folder(n, m) / "result.json").read_text())
    for name in ("A1", "B1"):
        drawing = dn.load(name); c = setup(name, levels[0]); q = fc.RHO * c["U"]**2 / 2; names = list(c["planes"])
        sets = list(drawing.get("coefficients", {"published": 0})); hand = {s: dn.calculate(drawing, s) for s in sets}
        total = {s: h["required_network_pressure_pa"] for s, h in hand.items()}
        best = hand[sets[-1]]; prof = hand_profile(c, best)
        assert abs(prof[-1, 1] - total[sets[-1]]) < 1e-6
        cut = [names[0], "V in", "X", "T"] if name == "B1" else names
        # The hand jump at X belongs to the stretch after X
        h_at = [0.0] + [float(np.interp(c["planes"][k] - 1e-9, prof[:, 0], prof[:, 1])) for k in cut[1:-1]] + [prof[-1, 1]]
        row = dict(hand_Pa={s: round(v, 5) for s, v in total.items()}, stretches=[f"{a} to {b}" for a, b in zip(cut, cut[1:])],
                   hand_stretches_Pa=[round(float(v), 4) for v in np.diff(h_at)], cfd={})
        for m in levels:
            r = read(name, m); pt = r["plane_total_pressure_Pa"]
            e = dict(loss_Pa=r["loss_Pa"], vs_hand_pct={s: round(100 * (r["loss_Pa"] / v - 1), 2) for s, v in total.items()},
                     stretches_Pa=[round(pt[a] - pt[b], 4) for a, b in zip(cut, cut[1:])])
            if name == "B1":
                # The network rebuilt from CFD of each fitting on its own: no interaction between fittings
                b, x = read("B1-bend-alone", m), read("B1-expansion-alone", m); g = {k["id"]: k for k in best["segments"]}
                L1 = g["s1"]["centreline_length_m"] + g["s2"]["centreline_length_m"]; L3 = g["s3"]["centreline_length_m"]
                f1, f2 = b["f_cfd_first_duct"], x["f_cfd_last_duct"]; q2 = q * (c["D"] / c["Dout"])**4
                parts = dict(friction=f1 * L1 / c["D"] * q + f2 * L3 / c["Dout"] * q2, bend=b["K_excess"] * q, expansion=x["K_excess"] * q)
                e["alone"] = dict(K_bend=b["K_excess"], K_expansion=x["K_excess"], f_100=f1, f_125=f2,
                                  parts_Pa={k: round(v, 4) for k, v in parts.items()}, sum_Pa=round(sum(parts.values()), 4),
                                  interaction_Pa=round(r["loss_Pa"] - sum(parts.values()), 4))
            row["cfd"][f"{m:g}"] = e
        if len(levels) > 1:
            a, b = (read(name, m)["loss_Pa"] for m in (levels[0], levels[-1])); row["mesh_change_pct"] = round(100 * (b / a - 1), 2)
        if name == "B1":
            k = {f["node"]: f["dp_pa"] for f in best["fittings"]}
            row["hand_parts_Pa"] = dict(friction=round(sum(s["dp_pa"] for s in best["segments"]), 4), bend=round(k["V"], 4), expansion=round(k["X"], 4))
        out[name] = row
    (ROOT / "comparison.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1)); plot(levels[-1])


def plot(m):
    """Total pressure along each network, relative to the terminal point: hand calculation against CFD."""
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "text.color": "#191919", "axes.labelcolor": "#666666",
                         "xtick.color": "#666666", "ytick.color": "#666666", "figure.facecolor": "#ffffff", "axes.facecolor": "#ffffff"})
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), layout="constrained")
    title = {"A1": "A1: straight run, 125 mm, 40 l/s", "B1": "B1: bend and sudden expansion, 20 l/s"}
    mark = {"B1": (("V in", "V out", "bend"), ("X", "X", "expansion"))}
    for ax, name in zip(axes, ("A1", "B1")):
        c, _, x, pt, _ = layers(name, m); P = c["planes"]; s0, s1 = P["U"], P["T"]; drawing = dn.load(name)
        prof = hand_profile(c, dn.calculate(drawing, list(drawing.get("coefficients", {"published": 0}))[-1]))
        w = (x > s0) & (x < s1); X = np.r_[s0, x[w], s1]; Y = np.interp(X, x, pt) - np.interp(s1, x, pt)
        for a, b, label in mark.get(name, ()):
            ax.axvspan(P[a] - s0 - 0.012, P[b] - s0 + 0.012, color="#e7e7e7", lw=0)
            ax.text((P[a] + P[b]) / 2 - s0, 1.01, label, transform=ax.get_xaxis_transform(), ha="center", va="bottom", color="#666666")
        ax.plot(prof[:, 0] - s0, prof[-1, 1] - prof[:, 1], color="#257de0", lw=2, label=f"Hand calculation, {prof[-1, 1]:.2f} Pa")
        ax.plot(X - s0, Y, color="#f47230", lw=2, label=f"CFD, finer mesh, {Y[0]:.2f} Pa")
        ax.set(xlabel="Distance along the duct from the unit [m]", ylabel="Total pressure above the terminal [Pa]",
               xlim=(0, s1 - s0), ylim=(0, None))
        ax.set_title(title[name], loc="left", pad=22, fontsize=11); ax.grid(color="#e7e7e7", lw=0.7); ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False); ax.spines[["left", "bottom"]].set_color("#c2c2c2"); ax.tick_params(length=0)
        ax.legend(frameon=False, loc="upper right")
    fig.savefig(ROOT / "comparison.png", dpi=130)


# Measured loss of a smooth or galvanised round 90 degree bend. K here is without the friction of the bend's own length.
# Ito's own point at R/r = 2.01, Re 1e5: equivalent length read from the vector marks of Crawford et al. 2007, Fig. 11b.
ITO_POINT = dict(Re=1e5, le_over_d=18.13, r_over_d=1.005)
# van Druenen et al. 2022 (CLIMA, CC-BY 4.0), measured, galvanised, D 200 mm, R/D = 1: Re, loss coefficient after taking off
# the straight duct, friction factor used for that. Dataset tue2022.elbow90.r1d.d200 in draft PR 6; about 20 % uncertain.
EINDHOVEN = [(33245, 0.3541, 0.02416), (42480, 0.3546, 0.02307), (55805, 0.3585, 0.02199), (69789, 0.3126, 0.02121),
             (88127, 0.3043, 0.02048), (101319, 0.3226, 0.02008), (115963, 0.3142, 0.01973), (133113, 0.2978, 0.0194)]


def ito_formula(re, R_over_r=2.0):
    """Ito 1960 as quoted by Crawford et al. 2007, eqs. 7 and 8; fitted for Re above 2e4 and R/r of 2.01 to 14.6."""
    gross = 0.00241 * (0.95 + 17.2 * R_over_r**-1.96) * 90 * re**-0.17 * R_over_r**0.84
    return gross - colebrook(re) * math.pi / 2 * R_over_r / 2


def bend():
    """Mesh trend, turbulence models and measurements for the R/D = 1 round bend."""
    read = lambda n, m: json.loads((folder(n, m) / "result.json").read_text()) if (folder(n, m) / "result.json").exists() else None
    out = {}
    for name in ("B1-bend-alone", "PR10-round-elbow", "elbow-Re50000", "elbow-Re100000"):
        rows = {}
        for model in ("kOmegaSST", *MODELS):
            n = name if model == "kOmegaSST" else f"{name}+{model}"
            got = {m: read(n, m) for m in (1.0, 1.35, 1.8225)}
            rows[model] = {f"{m:g}": {k: v[k] for k in ("K_excess", "K_gross", "f_cfd_first_duct", "cells", "converged", "iterations", "swing_pct_last1000")}
                           for m, v in got.items() if v}
            K = [v["K_excess"] for v in got.values() if v]
            if len(K) == 3:
                d1, d2 = K[1] - K[0], K[2] - K[1]
                if d1 * d2 > 0 and abs(d2) < abs(d1):      # steady approach: order, limit and grid convergence index
                    seen = math.log(d1 / d2) / math.log(1.35); row = dict(order_seen=round(seen, 2))
                    # The schemes are second order for velocity and first order for turbulence: use no higher order than those
                    for p in (min(seen, 2.0), min(seen, 1.0)):
                        g = 1.35**p - 1
                        row[f"order_{p:.3g}"] = dict(limit=round(K[2] + d2 / g, 4), gci_fine_pct=round(125 * abs(d2 / K[2]) / g, 1))
                    rows[model]["trend"] = row
                else:
                    rows[model]["trend"] = "no steady approach over the three meshes"
        re_ = setup(name, 1.0)["Re"]
        out[name] = dict(Re=round(re_, 1), ito_formula=round(ito_formula(re_), 4), models={k: v for k, v in rows.items() if v})
    f = colebrook(ITO_POINT["Re"])
    out["eindhoven_measured"] = [dict(Re=a, K_excess=round(b - c * math.pi / 2, 4)) for a, b, c in EINDHOVEN]
    out["ito_measured_point"] = dict(ITO_POINT, K_excess=round(f * (ITO_POINT["le_over_d"] - math.pi / 2 * ITO_POINT["r_over_d"]), 4))
    (ROOT / "bend.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1)); plot_bend(out)


def plot_bend(out):
    """Bend loss against Reynolds number: measurements in blue, CFD in orange."""
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "text.color": "#191919", "axes.labelcolor": "#666666",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    fig, ax = plt.subplots(figsize=(9.2, 5.2), layout="constrained"); blue, orange = "#257de0", "#f47230"
    re_ = np.geomspace(1.5e4, 1.5e5, 60); inside = re_ >= 2e4; ito = np.array([ito_formula(v) for v in re_])
    ax.plot(re_[inside], ito[inside], color=blue, lw=2, label="Ito's formula")
    ax.plot(re_[~inside], ito[~inside], color=blue, lw=2, ls=(0, (2, 2)), label="Ito's formula below its stated range")
    e = out["eindhoven_measured"]; K = np.array([v["K_excess"] for v in e]); z = np.array([b for _, b, _ in EINDHOVEN])
    ax.errorbar([v["Re"] for v in e], K, yerr=0.2 * z, fmt="o", ms=7, color=blue, mfc="white", mew=1.6, elinewidth=1, capsize=0,
                label="Measured, Eindhoven 2022 (about 20 % uncertain)")
    q = out["ito_measured_point"]; ax.plot(q["Re"], q["K_excess"], "D", ms=15, color=blue, mfc="none", mew=1.6, label="Ito's own measured point", zorder=3)
    runs = [v for v in out.values() if isinstance(v, dict) and "models" in v]
    for m, fill, size in (("1", "white", 8), ("1.35", "#fbc6ac", 8), ("1.8225", orange, 8)):
        pts = [(v["Re"], v["models"]["kOmegaSST"][m]["K_excess"]) for v in runs if m in v["models"].get("kOmegaSST", {})]
        if pts: ax.plot(*zip(*pts), "o", ms=size, color=orange, mfc=fill, mew=1.6, label=f"CFD k-omega SST, mesh {float(m):.3g}", zorder=4)
    for model, mark in (("LaunderSharmaKE", "^"), ("kEpsilonPhitF", "s")):
        pts = [(v["Re"], [w for k, w in v["models"][model].items() if k != "trend"][-1]["K_excess"]) for v in runs if model in v["models"]]
        if pts: ax.plot(*zip(*pts), mark, ms=8, color="#666666", mfc="white", mew=1.6, label=f"CFD {model}, finest mesh run", zorder=3)
    ax.set(xscale="log", xlabel="Reynolds number", ylabel="Bend loss coefficient K (own length's friction removed)", ylim=(0.15, 0.5), xlim=(1.4e4, 1.6e5))
    ticks = [15000, 20000, 30000, 50000, 100000, 150000]
    ax.set_xticks(ticks, [f"{v:,}".replace(",", " ") for v in ticks]); ax.minorticks_off(); ax.grid(color="#e7e7e7", lw=0.7); ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False); ax.spines[["left", "bottom"]].set_color("#c2c2c2"); ax.tick_params(length=0)
    ax.set_title("Round 90 degree bend, R/D = 1: measurement and CFD", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left", ncols=2, markerscale=0.8)
    fig.savefig(ROOT / "bend.png", dpi=130)


def parse(a):
    n, m, *k = a.split(":")
    return n, float(m), int(k[0]) if k else 4, int(k[1]) if len(k) > 1 else 4000, float(k[2]) if len(k) > 2 else None


def main(cmd, args):
    if cmd == "bend":
        bend(); return 0
    if cmd == "compare":
        compare([float(a) for a in args]); return 0
    jobs = [parse(a) for a in args]
    def one(j):
        try:
            if cmd in ("run", "mesh"): prepare(*j[:4])
            if cmd == "run": solve(*j[:3], j[4])
            if cmd in ("run", "check"): check(*j[:2])
        except Exception as e:
            print("FAILED", j, type(e).__name__, e, flush=True); return False
        return True
    with ThreadPoolExecutor(max(1, len(jobs))) as ex:
        return 0 if all(list(ex.map(one, jobs))) else 1


if __name__ == "__main__":
    if sys.argv[1:] != ["bend"] and (len(sys.argv) < 3 or sys.argv[1] not in ("run", "mesh", "check", "compare")):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2:]))
