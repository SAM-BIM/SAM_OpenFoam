# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Runtime verification of the wall-resolved (low-Re) wall boundary conditions in OpenFOAM v2606.

Checks on a converged wall-resolved case, using the solver's own output and an independent wall
distance (``checkMesh -writeFields '(wallDistance)'``, mesh-wave distance):

1. k = 0 on every wall face (``fixedValue 0``).
2. nut = 0 on every wall face (``nutLowReWallFunction``).
3. Every wall-adjacent cell is on the viscous branch of ``omegaWallFunction`` (stepwise blending):
   y+_k = Cmu^0.25 y sqrt(k_P) / nu < yPlusLam.
4. omega in each wall-adjacent cell equals omega_vis = 6 nu / (beta1 y^2) to a stated tolerance
   (the solver uses the near-wall face-normal distance; checkMesh uses mesh-wave distance, so a small
   difference is expected and reported).
5. Wall y+ from the solver's yPlus function object (reported; the WP1 gate applies to production meshes).

    python -m samfoam.verify_wall_bcs all runs/wr_smoke --mode docker
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

from . import foam
from .straight_pipe import PipeCase, write_case

CMU = 0.09
KAPPA = 0.41
E_WALL = 9.8
BETA1 = 0.075
OMEGA_REL_TOL = 0.02  # face-normal vs mesh-wave wall distance on a curved polygonal wall


def y_plus_lam(kappa: float = KAPPA, e: float = E_WALL) -> float:
    """Intersection of the viscous and log laws, y+ = ln(E y+)/kappa (as wallFunctionCoefficients)."""
    ypl = 11.0
    for _ in range(10):
        ypl = math.log(max(e * ypl, 1.0)) / kappa
    return ypl


def smoke_case(**overrides) -> PipeCase:
    """Short coarse wall-resolved pipe at the MVP point; for BC behaviour only, not physics."""
    params = dict(length_d=10.0, plane1_d=4.0, plane2_d=8.0, cells_per_d_axial=4.0, end_iterations=2000)
    params.update(overrides)
    return PipeCase.mvp_wall_resolved(**params)


def latest_time(case_dir: Path) -> Path:
    times = [p for p in Path(case_dir).iterdir() if p.is_dir() and re.fullmatch(r"\d+(\.\d+)?", p.name)]
    return max(times, key=lambda p: float(p.name))


def _as_list(value, n: int) -> list[float]:
    return list(value) if isinstance(value, list) else [float(value)] * n


def check(case_dir: Path, nu: float, beta1: float = BETA1, wall: str = "wall") -> dict:
    case_dir = Path(case_dir)
    tdir = latest_time(case_dir)
    patch = foam.read_patches(case_dir)[wall]
    owner = foam.read_owner(case_dir)
    cells = owner[patch["startFace"]: patch["startFace"] + patch["nFaces"]]
    n = patch["nFaces"]

    k = foam.read_scalar_field(tdir / "k")
    nut = foam.read_scalar_field(tdir / "nut")
    omega = foam.read_scalar_field(tdir / "omega")
    y = foam.read_scalar_field(tdir / "wallDistance")["internal"]
    k_cells = _as_list(k["internal"], len(y))
    om_cells = _as_list(omega["internal"], len(y))

    k_wall = _as_list(k["boundary"][wall]["value"], n)
    nut_wall = _as_list(nut["boundary"][wall]["value"], n)

    ypl = y_plus_lam()
    cmu25 = CMU ** 0.25
    yplus_k = [cmu25 * y[c] * math.sqrt(max(k_cells[c], 0.0)) / nu for c in cells]
    ratios = [om_cells[c] / (6.0 * nu / (beta1 * y[c] ** 2)) for c in cells]
    dev = [abs(r - 1.0) for r in ratios]

    log = (case_dir / "log.simpleFoam").read_text()
    m = re.findall(r"patch wall y\+ : min = (\S+), max = (\S+), average = (\S+)", log)
    yplus = dict(zip(("min", "max", "average"), map(float, m[-1]))) if m else None

    result = {
        "time": tdir.name,
        "wall_faces": n,
        "k_wall_max_abs": max(abs(v) for v in k_wall),
        "nut_wall_max_abs": max(abs(v) for v in nut_wall),
        "yplus_lam": ypl,
        "yplus_k_max": max(yplus_k),
        "omega_ratio_min": min(ratios),
        "omega_ratio_max": max(ratios),
        "omega_ratio_mean": sum(ratios) / len(ratios),
        "omega_rel_tol": OMEGA_REL_TOL,
        "wall_yplus": yplus,
        "bc_types": {"k": k["boundary"][wall]["type"], "omega": omega["boundary"][wall]["type"],
                     "nut": nut["boundary"][wall]["type"]},
    }
    result["checks"] = {
        "k_wall_zero": result["k_wall_max_abs"] == 0.0,
        "nut_wall_zero": result["nut_wall_max_abs"] == 0.0,
        "all_cells_viscous_branch": result["yplus_k_max"] < ypl,
        "omega_matches_viscous_value": max(dev) <= OMEGA_REL_TOL,
    }
    result["passed"] = all(result["checks"].values())
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=["write", "run", "check", "all"])
    ap.add_argument("case_dir", type=Path)
    ap.add_argument("--mode", choices=["docker", "native"], default="docker")
    args = ap.parse_args(argv)
    case = smoke_case()
    if args.action in ("write", "all"):
        case.validate()
        write_case(case, args.case_dir)
    if args.action in ("run", "all"):
        foam.run(args.case_dir, mode=args.mode)
        foam.run_script(args.case_dir, "checkMesh -latestTime -writeFields '(wallDistance)' "
                        "> log.checkMesh.wallDistance 2>&1", mode=args.mode)
    if args.action in ("check", "all"):
        result = check(args.case_dir, nu=case.fluid.nu)
        (Path(args.case_dir) / "samfoam_wall_bc_check.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        print("PASS" if result["passed"] else "FAIL")
        return 0 if result["passed"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
