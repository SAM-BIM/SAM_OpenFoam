# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
"""Duct-flow reference physics used to set up CFD cases and to check them.

All quantities are SI. Pressures are given either in Pa (static, ``rho`` given)
or as kinematic pressure in m2/s2 (OpenFOAM incompressible convention, p/rho).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

LAMINAR_LIMIT = 2300.0
TURBULENT_LIMIT = 4000.0


@dataclass(frozen=True)
class Fluid:
    """Constant-property fluid."""

    rho: float  # density [kg/m3]
    nu: float  # kinematic viscosity [m2/s]

    @property
    def mu(self) -> float:
        return self.rho * self.nu


# Dry air at 20 degC, 101.325 kPa (rounded handbook values).
AIR_20C = Fluid(rho=1.204, nu=1.516e-5)


def reynolds(velocity: float, diameter: float, nu: float) -> float:
    """Reynolds number Re = v D / nu."""
    if velocity <= 0 or diameter <= 0 or nu <= 0:
        raise ValueError("velocity, diameter and nu must be positive")
    return velocity * diameter / nu


def hydraulic_diameter_rect(width: float, height: float) -> float:
    """Hydraulic diameter of a rectangular duct, Dh = 4A/P = 2ab/(a+b)."""
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    return 2.0 * width * height / (width + height)


def dynamic_pressure(velocity: float, rho: float = 1.0) -> float:
    """0.5 rho v2. With rho=1 this is the kinematic dynamic pressure."""
    return 0.5 * rho * velocity * velocity


def haaland(re: float, rel_roughness: float = 0.0) -> float:
    """Haaland explicit approximation of the Darcy friction factor (turbulent)."""
    term = (rel_roughness / 3.7) ** 1.11 + 6.9 / re
    return (-1.8 * math.log10(term)) ** -2


def colebrook(re: float, rel_roughness: float = 0.0, tol: float = 1e-12, max_iter: int = 100) -> float:
    """Darcy friction factor from the Colebrook-White equation.

    Laminar flow (Re < 2300) returns 64/Re. The transition range 2300-4000
    is not well defined; Colebrook is applied there and callers should treat
    the result as indicative only.
    """
    if re <= 0:
        raise ValueError("Re must be positive")
    if rel_roughness < 0:
        raise ValueError("relative roughness must be >= 0")
    if re < LAMINAR_LIMIT:
        return 64.0 / re
    # Fixed-point iteration on x = 1/sqrt(f), seeded with Haaland.
    x = 1.0 / math.sqrt(haaland(re, rel_roughness))
    for _ in range(max_iter):
        x_new = -2.0 * math.log10(rel_roughness / 3.7 + 2.51 * x / re)
        if abs(x_new - x) < tol:
            return 1.0 / (x_new * x_new)
        x = x_new
    raise RuntimeError("Colebrook iteration did not converge")


def friction_pressure_drop(f: float, length: float, diameter: float, velocity: float, rho: float = 1.0) -> float:
    """Darcy-Weisbach: dp = f (L/D) 0.5 rho v2."""
    return f * (length / diameter) * dynamic_pressure(velocity, rho)


def friction_factor_from_gradient(dp_per_length: float, diameter: float, velocity: float, rho: float = 1.0) -> float:
    """Invert Darcy-Weisbach: f = (dp/L) D / (0.5 rho v2)."""
    return dp_per_length * diameter / dynamic_pressure(velocity, rho)


def loss_coefficient(dp_total: float, dp_friction: float, velocity: float, rho: float = 1.0) -> float:
    """Local loss coefficient K = (dp_total - dp_friction) / (0.5 rho v2).

    ``dp_total`` is the total-pressure drop measured across the fitting
    section; ``dp_friction`` is the friction loss of the straight duct over the
    same measured length, which is not part of the fitting's local loss.
    ``velocity`` is the reference velocity the coefficient is defined against.
    """
    return (dp_total - dp_friction) / dynamic_pressure(velocity, rho)


def friction_velocity(velocity: float, f: float) -> float:
    """u_tau = v sqrt(f/8) for fully developed pipe flow."""
    return velocity * math.sqrt(f / 8.0)


def wall_distance_for_yplus(y_plus: float, u_tau: float, nu: float) -> float:
    """Wall distance y giving the requested y+ = y u_tau / nu."""
    return y_plus * nu / u_tau


def inlet_turbulence(velocity: float, diameter: float, intensity: float = 0.05,
                     length_scale_ratio: float = 0.07, c_mu: float = 0.09) -> tuple[float, float]:
    """Inlet k [m2/s2] and omega [1/s] from turbulence intensity and length scale."""
    k = 1.5 * (intensity * velocity) ** 2
    length = length_scale_ratio * diameter
    omega = math.sqrt(k) / (c_mu ** 0.25 * length)
    return k, omega
