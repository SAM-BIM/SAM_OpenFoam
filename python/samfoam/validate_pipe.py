# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Straight-pipe validation: CFD friction factor vs Colebrook.

    python -m samfoam.validate_pipe write   runs/pipe_L1
    python -m samfoam.validate_pipe run     runs/pipe_L1 --mode docker
    python -m samfoam.validate_pipe check   runs/pipe_L1
    python -m samfoam.validate_pipe all     runs/pipe_L1 --mesh-level 1.0
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from . import foam
from .physics import friction_factor_from_gradient
from .straight_pipe import PipeCase, write_case

DEFAULT_TOLERANCE = 0.05  # 5 % on the friction factor (initial acceptance band)


@dataclass
class PipeResult:
    re: float
    f_cfd: float
    f_colebrook: float
    rel_error: float
    plane_drift: float  # relative change of dp over the last 10 % of iterations
    passed: bool

    def as_dict(self) -> dict:
        return dict(vars(self))


def evaluate(case: PipeCase, p1: list[tuple[float, float]], p2: list[tuple[float, float]],
             tolerance: float = DEFAULT_TOLERANCE) -> PipeResult:
    """Friction factor from area-averaged kinematic pressure on the two planes."""
    n = min(len(p1), len(p2))
    if n < 2:
        raise ValueError("need at least two samples per plane")
    dp = [a[1] - b[1] for a, b in zip(p1[:n], p2[:n])]
    dp_final = dp[-1]
    tail = dp[-max(2, n // 10):]
    drift = abs(tail[-1] - tail[0]) / abs(dp_final) if dp_final else float("inf")
    gap = (case.plane2_d - case.plane1_d) * case.diameter
    f_cfd = friction_factor_from_gradient(dp_final / gap, case.diameter, case.velocity)
    f_ref = case.f_reference
    err = (f_cfd - f_ref) / f_ref
    return PipeResult(case.re, f_cfd, f_ref, err, drift,
                      passed=abs(err) <= tolerance and drift < 1e-3)


def _case_from_dir(case_dir: Path) -> PipeCase:
    manifest = json.loads((case_dir / "samfoam_case.json").read_text())
    params = dict(manifest["parameters"])
    params.pop("fluid", None)
    return PipeCase(**params)


def check(case_dir: Path, tolerance: float = DEFAULT_TOLERANCE) -> PipeResult:
    case_dir = Path(case_dir)
    case = _case_from_dir(case_dir)
    res = evaluate(case, foam.read_surface_field_value(case_dir, "plane1"),
                   foam.read_surface_field_value(case_dir, "plane2"), tolerance)
    (case_dir / "samfoam_result.json").write_text(json.dumps(res.as_dict(), indent=2))
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["write", "run", "check", "all"])
    ap.add_argument("case_dir", type=Path)
    ap.add_argument("--diameter", type=float, default=0.2, help="m")
    ap.add_argument("--velocity", type=float, default=5.0, help="m/s")
    ap.add_argument("--mesh-level", type=float, default=1.0)
    ap.add_argument("--iterations", type=int, default=3000)
    ap.add_argument("--mode", choices=["docker", "native"], default="docker")
    ap.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE)
    args = ap.parse_args(argv)

    if args.action in ("write", "all"):
        case = PipeCase(diameter=args.diameter, velocity=args.velocity,
                        mesh_level=args.mesh_level, end_iterations=args.iterations)
        write_case(case, args.case_dir)
        nc, nr, nz = case.counts()
        print(f"written {args.case_dir}: Re={case.re:.0f}, cells={(nc * nc + 4 * nc * nr) * nz}, "
              f"f_Colebrook={case.f_reference:.5f}, est. wall y+={case.estimated_wall_yplus():.0f}")
        if case.estimated_wall_yplus() < 30:
            print("WARNING: estimated wall y+ < 30, below the wall-function range; "
                  "results at this mesh level are not comparable with coarser levels.")
    if args.action in ("run", "all"):
        foam.run(args.case_dir, mode=args.mode)
    if args.action in ("check", "all"):
        res = check(args.case_dir, args.tolerance)
        print(json.dumps(res.as_dict(), indent=2))
        print("PASS" if res.passed else "FAIL")
        return 0 if res.passed else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
