"""Tests for the minimum breaker floor per circuit category.

Regra prática de referência: Iluminação nunca abaixo de 10A, TUG nunca
abaixo de 16A — mesmo quando a corrente real calculada seria menor.
Circuitos "specific" (TUE) continuam dimensionados só pela potência real.
"""
import math

from electrical.calculator import BREAKER_MIN_BY_TYPE, calculateCircuit


def test_constants_exist():
    assert BREAKER_MIN_BY_TYPE == {"lighting": 10.0, "sockets": 16.0}


def test_lighting_low_power_keeps_minimum_breaker():
    """300VA de iluminação → corrente real ~1.4A; disjuntor mantém-se 10A."""
    result = calculateCircuit(300, 220, "lighting", cos_phi=0.95)
    assert math.isclose(result.nominalCurrent_A, 1.44, abs_tol=0.01)
    assert result.breaker_A == 10.0


def test_sockets_low_power_floor_raises_breaker_to_16A():
    """300VA de tomadas → sem piso seria 10A; com piso passa a 16A."""
    result = calculateCircuit(300, 220, "sockets", cos_phi=0.95)
    assert result.breaker_A == 16.0
    # O cabo deve refletir a corrente mais alta (In=16A → 2,5 mm², Iz=21A).
    assert result.cableSection_mm2 == 2.5


def test_specific_no_floor_applied():
    """TUE de 6000W → dimensionado só pela corrente real, sem piso."""
    result = calculateCircuit(6000, 220, "specific", cos_phi=0.95)
    Ib = 6000 / (220 * 0.95)
    expected = 10.0
    for rating in [10, 16, 20, 25, 32, 40, 50, 63]:
        if rating >= Ib * 1.25:
            expected = float(rating)
            break
    assert result.breaker_A == expected


def test_sockets_high_current_floor_does_not_interfere():
    """Tomadas já acima do piso (3000W ≈ 14,4A ×1,25 ≈ 18A) → 20A, sem alteração."""
    result = calculateCircuit(3000, 220, "sockets", cos_phi=0.95)
    assert result.breaker_A == 20.0