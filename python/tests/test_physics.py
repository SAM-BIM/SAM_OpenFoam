# SPDX-License-Identifier: LGPL-3.0-or-later
# Copyright (c) 2020-2026 Michal Dengusiak & Jakub Ziolkowski and contributors
import math

import pytest

from samfoam import physics as ph


@pytest.mark.parametrize("re", [5e3, 1e4, 1e5, 1e6, 1e7])
@pytest.mark.parametrize("eps", [0.0, 1e-4, 1e-3, 1e-2])
def test_colebrook_satisfies_equation_and_matches_haaland(re, eps):
    f = ph.colebrook(re, eps)
    lhs = 1 / math.sqrt(f)
    rhs = -2 * math.log10(eps / 3.7 + 2.51 / (re * math.sqrt(f)))
    assert lhs == pytest.approx(rhs, rel=1e-10)
    # Haaland is quoted as within about 2 % of Colebrook.
    assert ph.haaland(re, eps) == pytest.approx(f, rel=0.02)


def test_colebrook_smooth_reference_value():
    # Smooth pipe, Re = 1e5: Moody/Colebrook value ~0.0180.
    assert ph.colebrook(1e5) == pytest.approx(0.0180, rel=0.005)


def test_laminar_branch():
    assert ph.colebrook(1000) == pytest.approx(0.064)


def test_hydraulic_diameter():
    assert ph.hydraulic_diameter_rect(0.3, 0.3) == pytest.approx(0.3)
    assert ph.hydraulic_diameter_rect(0.4, 0.2) == pytest.approx(0.26667, rel=1e-4)


def test_friction_round_trip():
    f, d, v = 0.02, 0.2, 5.0
    dp = ph.friction_pressure_drop(f, 10.0, d, v, rho=1.2)
    assert dp == pytest.approx(0.02 * 50 * 0.5 * 1.2 * 25)
    assert ph.friction_factor_from_gradient(dp / 10.0, d, v, rho=1.2) == pytest.approx(f)


def test_loss_coefficient_removes_friction():
    v = 4.0
    q = ph.dynamic_pressure(v)
    assert ph.loss_coefficient(dp_total=1.3 * q, dp_friction=0.3 * q, velocity=v) == pytest.approx(1.0)


def test_inlet_turbulence_values():
    k, omega = ph.inlet_turbulence(5.0, 0.2, intensity=0.05, length_scale_ratio=0.07)
    assert k == pytest.approx(0.09375)
    assert omega == pytest.approx(math.sqrt(0.09375) / (0.09 ** 0.25 * 0.014))
