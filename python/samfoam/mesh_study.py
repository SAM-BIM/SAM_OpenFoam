# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""WP1 three-mesh study: wall-resolved straight pipe at the MVP point (Phase 4 plan, WP1 items 2-7).

Meant to run on a workstation (Docker or a native OpenFOAM v2606), in parallel:

    python -m samfoam.mesh_study plan    ../runs/wp1
    python -m samfoam.mesh_study all     ../runs/wp1 --cores 8 --mode docker
    python -m samfoam.mesh_study collect ../runs/wp1      # copies small evidence into documentation/

``run`` skips a mesh that already finished (``--force`` re-runs it), so an interrupted study can be
resumed with the same command. ``check`` never runs OpenFOAM. ``--pilot`` writes a short, coarse
variant of the same pipeline (10 D pipe, planes at 4-8 D): it exercises every step and is **not**
the study; its friction factors are those of developing flow.

Per mesh: cell count, representative size h = (V/N)^(1/3), achieved refinement ratios, wall layer
(first cell, growth), mesh section area (inlet patch and each plane) against the polygon and the
circle, wetted perimeter and hydraulic diameter, bulk velocity from the inlet flux, mass imbalance
inlet/outlet, pressure gradient from a least-squares line through the planes, f on the hydraulic
diameter and the bulk velocity, iterative drift, wall y+ and the low-Re wall-BC check, run time.
Across meshes: Celik et al. (2008) observed order, convergence type and GCI_fine (Fs = 1.25);
no Richardson value is reported outside the asymptotic range.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import foam
from . import verify_wall_bcs as wallbc
from .physics import colebrook
from .straight_pipe import PipeCase, sample_plane_name, write_case

# Mesh levels multiply every cell count and divide the first-cell height. Cell counts are rounded, so
# the levels are chosen for achieved ratios h_coarse/h_medium and h_medium/h_fine >= 1.3 (1.303, 1.306);
# 1.3 and 1.69 would give 1.299 for the coarse pair. Plan WP1 item 2.
STUDY_LEVELS = (1.0, 1.31, 1.71)
MIN_RATIO = 1.3
STUDY_PLANES_D = (30.0, 35.0, 40.0, 45.0, 50.0, 55.0)  # plan WP1 item 4: 30-55 D, linear fit
PILOT_PLANES_D = (4.0, 5.0, 6.0, 7.0, 8.0)
FS = 1.25  # GCI safety factor for a three-grid study (Celik et al. 2008)
# "In the asymptotic range" (provisional, for review; not defined by Celik et al.):
# - observed order p within P_RANGE: the schemes are second order for U and first-order upwind for k and
#   omega, so a formal order of 1-2 is expected; p far outside that is not asymptotic behaviour;
# - |GCI_32 / (r21^p GCI_21) - 1| <= ASYMPTOTIC_TOL. With a constant ratio three grids fit a power law
#   exactly, so this ratio is close to phi1/phi2 by construction and is a weak check on its own.
P_RANGE = (0.5, 3.0)
ASYMPTOTIC_TOL = 0.10
DRIFT_SAMPLES = 10  # last N plane samples (writeInterval 10 -> last 100 iterations) for iterative drift
YPLUS_GATE = 1.0
DEFAULT_ITERATIONS = 8000  # upper bound; residualControl normally stops earlier


# ----- study definition ---------------------------------------------------------------------------

def study_case(level: float, pilot: bool = False, **overrides) -> PipeCase:
    if pilot:
        params = dict(length_d=10.0, plane1_d=4.0, plane2_d=8.0, cells_per_d_axial=4.0,
                      sample_planes_d=PILOT_PLANES_D, end_iterations=3000)
    else:
        params = dict(length_d=60.0, plane1_d=30.0, plane2_d=55.0, sample_planes_d=STUDY_PLANES_D,
                      end_iterations=DEFAULT_ITERATIONS)
    params.update(mesh_level=level, **overrides)
    return PipeCase.mvp_wall_resolved(**params)


def level_name(level: float) -> str:
    return "L" + f"{level:.2f}".replace(".", "p")


def plan_rows(levels=STUDY_LEVELS, pilot: bool = False) -> list[dict]:
    rows = []
    for level in levels:
        c = study_case(level, pilot)
        c.validate()
        n = c.n_cells()
        volume = c.mesh_area() * c.length
        rows.append({
            "level": level, "name": level_name(level), "counts": c.counts(), "cells": n,
            "h": (volume / n) ** (1.0 / 3.0), "first_cell": c.first_cell_height(),
            "wall_growth": c.wall_growth_ratio(), "est_wall_yplus": c.estimated_wall_yplus(),
            # Rough planning figure only (about 1 kB per cell for simpleFoam k-omega SST); measured
            # values replace it.
            "est_memory_gb": n * 1.0e-6,
        })
    for coarse, finer in zip(rows, rows[1:]):
        finer["ratio_to_previous"] = coarse["h"] / finer["h"]
    return rows


def refinement_warnings(rows: list[dict]) -> list[str]:
    return [f"{r['name']}: achieved refinement ratio {r['ratio_to_previous']:.4f} < {MIN_RATIO}"
            for r in rows if r.get("ratio_to_previous", MIN_RATIO) < MIN_RATIO]


# ----- Celik et al. (2008) ------------------------------------------------------------------------

def gci_celik(h: tuple[float, float, float], phi: tuple[float, float, float], fs: float = FS,
              asymptotic_tol: float = ASYMPTOTIC_TOL, p_range: tuple[float, float] = P_RANGE) -> dict:
    """Three-grid Richardson/GCI procedure of Celik et al. (2008), J. Fluids Eng. 130, 078001.

    ``h`` and ``phi`` are ordered fine, medium, coarse (h1 < h2 < h3). Returns the refinement ratios,
    convergence type (R = eps21/eps32: monotonic 0 < R < 1, oscillatory R < 0, divergent R >= 1),
    and for monotonic convergence the observed order p, the extrapolated value, e_a21, e_ext21,
    GCI_fine21, GCI_32 and the asymptotic-range ratio GCI_32 / (r21^p GCI_21). The extrapolated value
    and e_ext21 are None unless p lies within ``p_range`` and that ratio is within ``asymptotic_tol``
    of 1 (see P_RANGE for why both).
    """
    h1, h2, h3 = h
    p1, p2, p3 = phi
    if not (0 < h1 < h2 < h3):
        raise ValueError("need 0 < h1 < h2 < h3 (fine, medium, coarse)")
    if not all(math.isfinite(v) for v in (*h, *phi)):
        raise ValueError("non-finite input")
    r21, r32 = h2 / h1, h3 / h2
    eps21, eps32 = p2 - p1, p3 - p2
    out = {"r21": r21, "r32": r32, "eps21": eps21, "eps32": eps32, "fs": fs,
           "p": None, "phi_ext21": None, "e_a21": abs(eps21 / p1) if p1 else None,
           "e_ext21": None, "gci_fine21": None, "gci_32": None, "asymptotic_ratio": None,
           "in_asymptotic_range": False}
    if eps21 == 0.0 or eps32 == 0.0:
        out["convergence"] = "indeterminate"  # identical solutions on two grids
        return out
    ratio = eps21 / eps32
    out["R"] = ratio
    if ratio < 0:
        out["convergence"] = "oscillatory"
        return out
    if ratio >= 1:
        out["convergence"] = "divergent"
        return out
    out["convergence"] = "monotonic"
    s = math.copysign(1.0, eps32 / eps21)
    p = abs(math.log(abs(eps32 / eps21))) / math.log(r21)  # q(p) = 0 start
    for _ in range(500):
        q = math.log((r21 ** p - s) / (r32 ** p - s))
        p_new = abs(math.log(abs(eps32 / eps21)) + q) / math.log(r21)
        if abs(p_new - p) < 1e-12:
            p = p_new
            break
        p = p_new
    out["p"] = p
    phi_ext = (r21 ** p * p1 - p2) / (r21 ** p - 1.0)
    e_a21 = abs((p1 - p2) / p1)
    e_a32 = abs((p2 - p3) / p2)
    gci21 = fs * e_a21 / (r21 ** p - 1.0)
    gci32 = fs * e_a32 / (r32 ** p - 1.0)
    ar = gci32 / (r21 ** p * gci21)
    out.update(gci_fine21=gci21, gci_32=gci32, asymptotic_ratio=ar, p_range=list(p_range),
               in_asymptotic_range=p_range[0] <= p <= p_range[1] and abs(ar - 1.0) <= asymptotic_tol)
    if out["in_asymptotic_range"]:
        out.update(phi_ext21=phi_ext, e_ext21=abs((phi_ext - p1) / phi_ext))
    return out


# ----- per-mesh post-processing -------------------------------------------------------------------

def linear_fit(x: list[float], y: list[float]) -> dict:
    """Least-squares line y = a + b x with R^2 and the largest residual."""
    n = len(x)
    if n < 3 or n != len(y):
        raise ValueError("need at least three (x, y) pairs")
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((xi - mx) ** 2 for xi in x)
    sxy = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    b = sxy / sxx
    a = my - b * mx
    res = [yi - (a + b * xi) for xi, yi in zip(x, y)]
    syy = sum((yi - my) ** 2 for yi in y)
    return {"intercept": a, "slope": b, "r2": 1.0 - sum(r * r for r in res) / syy if syy else 1.0,
            "max_abs_residual": max(abs(r) for r in res)}


def _log_values(log: str) -> dict:
    out: dict = {}
    m = re.findall(r"SIMPLE solution converged in (\d+) iterations", log)
    out["converged_iterations"] = int(m[-1]) if m else None
    times = re.findall(r"^Time = (\S+)", log, re.M)
    out["last_iteration"] = float(times[-1]) if times else None
    m = re.findall(r"ExecutionTime = (\S+) s\s+ClockTime = (\S+) s", log)
    out["execution_time_s"], out["clock_time_s"] = (float(m[-1][0]), float(m[-1][1])) if m else (None, None)
    m = re.findall(r"time step continuity errors : sum local = (\S+), global = (\S+), cumulative = (\S+)", log)
    if m:
        out["continuity_sum_local"], out["continuity_global"], out["continuity_cumulative"] = map(float, m[-1])
    m = re.findall(r"patch wall y\+ : min = (\S+), max = (\S+), average = (\S+)", log)
    out["wall_yplus"] = dict(zip(("min", "max", "average"), map(float, m[-1]))) if m else None
    return out


def _case_from_manifest(case_dir: Path) -> PipeCase:
    params = dict(json.loads((case_dir / "samfoam_case.json").read_text())["parameters"])
    params.pop("fluid", None)
    return PipeCase(**params)


def evaluate_case(case_dir: Path) -> dict:
    """Post-process one finished study case. Raises when its outputs are missing or non-finite."""
    case_dir = Path(case_dir)
    case = _case_from_manifest(case_dir)
    nu = case.fluid.nu
    z = [zd * case.diameter for zd in case.sample_planes_d]
    p_last, drift, plane_area = [], [], []
    series = {}
    for zd in case.sample_planes_d:
        name = sample_plane_name(zd)
        rows = foam.read_surface_field_value(case_dir, name)
        series[name] = rows
        p_last.append(rows[-1][1])
        plane_area.append(foam.read_surface_field_header(case_dir, name)["Area"])
    inlet = foam.read_surface_field_value(case_dir, "inletFlux")
    outlet = foam.read_surface_field_value(case_dir, "outletFlux")
    area = foam.read_surface_field_header(case_dir, "inletFlux")["Area"]
    q_in, q_out = inlet[-1][1], outlet[-1][1]
    values = [*p_last, *plane_area, area, q_in, q_out]
    if not all(math.isfinite(v) for v in values):
        raise ValueError(f"{case_dir}: non-finite plane pressure, area or flux")
    if q_in >= 0 or q_out <= 0:
        raise ValueError(f"{case_dir}: expected inflow at the inlet (phi < 0) and outflow at the outlet")

    fit = linear_fit(z, p_last)
    grad = -fit["slope"]  # kinematic pressure drop per metre
    # Iterative drift of the gradient over the last DRIFT_SAMPLES samples of the end planes.
    first, last = series[sample_plane_name(case.sample_planes_d[0])], series[sample_plane_name(case.sample_planes_d[-1])]
    n = min(len(first), len(last))
    gap = z[-1] - z[0]
    g_hist = [(a[1] - b[1]) / gap for a, b in zip(first[:n], last[:n])]
    tail = g_hist[-min(DRIFT_SAMPLES, n):]
    drift = (max(tail) - min(tail)) / abs(g_hist[-1]) if g_hist[-1] else float("inf")

    perimeter = case.mesh_perimeter()
    dh = 4.0 * area / perimeter
    u_bulk = -q_in / area
    f_dh = grad * dh / (0.5 * u_bulk ** 2)
    re_b = u_bulk * dh / nu
    f_nominal = grad * case.diameter / (0.5 * case.velocity ** 2)
    owner = case_dir / "constant" / "polyMesh" / "owner"
    counts = foam.read_mesh_counts(case_dir) if owner.is_file() else None
    n_cells = counts["nCells"] if counts else case.n_cells()
    volume = area * case.length

    log = _log_values((case_dir / "log.simpleFoam").read_text())
    timing_path = case_dir / "samfoam_timing.json"
    wall_check_path = case_dir / "samfoam_wall_bc_check.json"
    result = {
        "case_dir": case_dir.name, "mesh_level": case.mesh_level, "counts": list(case.counts()),
        "cells": n_cells, "h": (volume / n_cells) ** (1.0 / 3.0),
        "first_cell_height": case.first_cell_height(), "wall_growth": case.wall_growth_ratio(),
        "area_inlet": area, "area_planes": plane_area, "area_polygon": case.mesh_area(),
        "area_circle": math.pi * case.radius ** 2, "perimeter_polygon": perimeter,
        "hydraulic_diameter": dh, "diameter_nominal": case.diameter,
        "q_inlet": -q_in, "q_outlet": q_out, "mass_imbalance": (q_out + q_in) / -q_in,
        "u_bulk": u_bulk, "u_nominal": case.velocity, "re_bulk": re_b,
        "planes_d": list(case.sample_planes_d), "p_planes": p_last, "fit": fit,
        "dpdx": grad, "gradient_drift": drift,
        "f": f_dh, "f_basis": "hydraulic diameter of the mesh section and bulk velocity from the inlet flux",
        "f_nominal_basis": f_nominal, "f_colebrook_at_re_bulk": colebrook(re_b, 0.0),
        "solver": log,
        "timing": json.loads(timing_path.read_text()) if timing_path.is_file() else None,
        "wall_bc_check": json.loads(wall_check_path.read_text()) if wall_check_path.is_file() else None,
    }
    result["f_rel_colebrook"] = result["f"] / result["f_colebrook_at_re_bulk"] - 1.0
    wy = (log["wall_yplus"] or {}).get("max")
    result["gates"] = {
        "yplus_max_le_1": wy is not None and wy <= YPLUS_GATE,
        "converged": log["converged_iterations"] is not None,
        "wall_bcs_pass": bool(result["wall_bc_check"] and result["wall_bc_check"].get("passed")),
    }
    return result


def evaluate_study(root: Path, levels=STUDY_LEVELS) -> dict:
    root = Path(root)
    cases = [evaluate_case(root / level_name(lv)) for lv in levels]
    out = {"levels": list(levels), "cases": cases, "gci": None, "notes": []}
    if len(cases) == 3:
        order = sorted(cases, key=lambda c: c["h"])
        h = tuple(c["h"] for c in order)
        # U_b is fixed by the plug inlet (differences are round-off), so GCI is not applied to it.
        for key in ("f", "dpdx"):
            out.setdefault("gci_by_quantity", {})[key] = gci_celik(h, tuple(c[key] for c in order))
        out["gci"] = out["gci_by_quantity"]["f"]
        fine, medium = order[0], order[1]
        change = abs(fine["f"] - medium["f"]) / abs(fine["f"])
        out["iterative_vs_mesh"] = {"fine_drift": fine["gradient_drift"], "fine_to_medium_change": change,
                                    "ratio": fine["gradient_drift"] / change if change else None}
        if not out["gci"]["in_asymptotic_range"]:
            out["notes"].append("not in the asymptotic range: no Richardson extrapolation reported")
    if not all(all(c["gates"].values()) for c in cases):
        out["notes"].append("a per-mesh gate failed: see cases[].gates")
    return out


def summary_markdown(study: dict) -> str:
    lines = ["| Mesh | Cells | h (mm) | y+ max | U_b (m/s) | D_h (mm) | dp/dx (m/s^2 /m) | f | f / Colebrook - 1 "
             "| drift | imbalance | iterations | clock (s) | gates |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in study["cases"]:
        wy = (c["solver"]["wall_yplus"] or {}).get("max")
        it = c["solver"]["converged_iterations"] or c["solver"]["last_iteration"]
        clock = (c["timing"] or {}).get("solve_wall_s") or c["solver"]["clock_time_s"]
        lines.append(
            f"| {c['case_dir']} | {c['cells']} | {c['h'] * 1e3:.3f} | {f'{wy:.3f}' if wy is not None else '-'} "
            f"| {c['u_bulk']:.5f} | {c['hydraulic_diameter'] * 1e3:.3f} | {c['dpdx']:.6g} | {c['f']:.6f} "
            f"| {c['f_rel_colebrook']:+.4f} | {c['gradient_drift']:.1e} | {c['mass_imbalance']:.1e} "
            f"| {it} | {f'{clock:.0f}' if clock is not None else '-'} "
            f"| {'PASS' if all(c['gates'].values()) else 'FAIL ' + ','.join(k for k, v in c['gates'].items() if not v)} |")
    g = study.get("gci")
    if g:
        lines += ["", f"Celik GCI on f: convergence {g['convergence']}, r21 {g['r21']:.4f}, r32 {g['r32']:.4f}"]
        if g["p"] is not None:
            lines.append(f"p {g['p']:.3f}, e_a21 {g['e_a21']:.3e}, GCI_fine21 {g['gci_fine21']:.3e}, "
                         f"asymptotic ratio {g['asymptotic_ratio']:.3f}; "
                         f"{'in' if g['in_asymptotic_range'] else 'not in'} the asymptotic range "
                         f"(p in {P_RANGE}, ratio within +-{ASYMPTOTIC_TOL})")
        if g["phi_ext21"] is not None:
            lines.append(f"f_ext21 {g['phi_ext21']:.6f}, e_ext21 {g['e_ext21']:.3e}")
    lines += [f"- {n}" for n in study.get("notes", [])]
    return "\n".join(lines) + "\n"


# ----- driver -------------------------------------------------------------------------------------

def _done(case_dir: Path) -> bool:
    t = case_dir / "samfoam_timing.json"
    return t.is_file() and json.loads(t.read_text()).get("completed", False)


def run_case(case_dir: Path, cores: int, mode: str, force: bool = False) -> dict:
    case_dir = Path(case_dir)
    if _done(case_dir) and not force:
        print(f"{case_dir.name}: already completed, skipped (use --force to re-run)")
        return json.loads((case_dir / "samfoam_timing.json").read_text())
    timing = {"cores": cores, "mode": mode, "completed": False, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    t0 = time.perf_counter()
    foam.run(case_dir, mode=mode, cores=cores)
    timing["solve_wall_s"] = time.perf_counter() - t0
    t1 = time.perf_counter()
    foam.run_script(case_dir, "checkMesh -latestTime -writeFields '(wallDistance)' "
                    "> log.checkMesh.wallDistance 2>&1", mode=mode)
    timing["wall_distance_s"] = time.perf_counter() - t1
    timing["completed"] = True
    (case_dir / "samfoam_timing.json").write_text(json.dumps(timing, indent=2))
    return timing


def check_wall(case_dir: Path) -> dict:
    case = _case_from_manifest(case_dir)
    try:
        result = wallbc.check(case_dir, nu=case.fluid.nu)
    except (ValueError, FileNotFoundError) as exc:
        result = {"passed": False, "error": f"{type(exc).__name__}: {exc}"}
    (Path(case_dir) / "samfoam_wall_bc_check.json").write_text(json.dumps(result, indent=2))
    return result


EVIDENCE_FILES = ("samfoam_case.json", "samfoam_timing.json", "samfoam_wall_bc_check.json",
                  "log.blockMesh", "log.checkMesh", "log.decomposePar", "log.reconstructPar")


def collect(root: Path, dest: Path, levels=STUDY_LEVELS) -> Path:
    """Copy the small evidence files (no fields) into ``dest`` for committing."""
    root, dest = Path(root), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("study_result.json", "study_summary.md"):
        if (root / name).is_file():
            shutil.copy2(root / name, dest / name)
    for lv in levels:
        src, out = root / level_name(lv), dest / level_name(lv)
        out.mkdir(exist_ok=True)
        for name in EVIDENCE_FILES:
            if (src / name).is_file():
                shutil.copy2(src / name, out / name)
        log = src / "log.simpleFoam"
        if log.is_file():
            (out / "log.simpleFoam.tail.txt").write_text("\n".join(log.read_text().splitlines()[-80:]) + "\n")
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["plan", "write", "run", "check", "all", "collect"])
    ap.add_argument("root", type=Path, help="study folder; one sub-folder per mesh")
    ap.add_argument("--cores", type=int, default=1)
    ap.add_argument("--mode", choices=["docker", "native"], default="docker")
    ap.add_argument("--levels", type=float, nargs="+", default=list(STUDY_LEVELS))
    ap.add_argument("--pilot", action="store_true", help="short coarse pipeline check, not the study")
    ap.add_argument("--force", action="store_true", help="re-run meshes that already completed")
    ap.add_argument("--dest", type=Path, default=Path(__file__).resolve().parents[2]
                    / "documentation" / "wp1-evidence" / "mesh-study")
    args = ap.parse_args(argv)
    levels = tuple(args.levels)
    root = args.root

    if args.action == "plan":
        rows = plan_rows(levels, args.pilot)
        print(f"{'mesh':8} {'counts (core, radial, axial)':30} {'cells':>10} {'h mm':>8} {'ratio':>6} "
              f"{'first cell m':>13} {'growth':>7} {'est y+':>7} {'est GB':>7}")
        for r in rows:
            ratio = f"{r['ratio_to_previous']:.3f}" if "ratio_to_previous" in r else "-"
            print(f"{r['name']:8} {str(r['counts']):30} {r['cells']:>10} {r['h'] * 1e3:>8.3f} {ratio:>6} "
                  f"{r['first_cell']:>13.4e} {r['wall_growth']:>7.4f} {r['est_wall_yplus']:>7.3f} "
                  f"{r['est_memory_gb']:>7.2f}")
        for w in refinement_warnings(rows):
            print("WARNING:", w)
        return 0
    if args.action in ("write", "all"):
        warnings = refinement_warnings(plan_rows(levels, args.pilot))
        if warnings:
            print("\n".join(warnings), file=sys.stderr)
            if not args.pilot:  # the pilot only exercises the pipeline; the study must meet r >= 1.3
                print("refusing to write: refine the levels (plan WP1 item 2 needs r >= 1.3)", file=sys.stderr)
                return 2
        for lv in levels:
            d = root / level_name(lv)
            if (d / "samfoam_case.json").is_file() and not args.force:
                print(f"{d.name}: case exists, not rewritten")
                continue
            write_case(study_case(lv, args.pilot), d)
            print(f"written {d}")
    if args.action in ("run", "all"):
        for lv in levels:
            d = root / level_name(lv)
            t = run_case(d, args.cores, args.mode, args.force)
            print(f"{d.name}: solve {t.get('solve_wall_s', 0):.0f} s on {t['cores']} core(s)")
    if args.action in ("check", "all"):
        for lv in levels:
            check_wall(root / level_name(lv))
        study = evaluate_study(root, levels)
        study["pilot"] = args.pilot
        (root / "study_result.json").write_text(json.dumps(study, indent=2))
        md = summary_markdown(study)
        (root / "study_summary.md").write_text(md)
        print(md)
        return 0 if all(all(c["gates"].values()) for c in study["cases"]) else 1
    if args.action == "collect":
        print(f"evidence copied to {collect(root, args.dest, levels)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
