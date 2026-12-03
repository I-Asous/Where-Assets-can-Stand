"""Wind math against hand calculations and ASCE 7-16 Table 26.10-1."""
from __future__ import annotations

import pytest

from core import wind
from core.wind import Asset


# ASCE 7-16 Table 26.10-1 (two-decimal table values)
@pytest.mark.parametrize("exposure,z,table", [
    ("B", 0, 0.57), ("B", 15, 0.57), ("B", 30, 0.70), ("B", 60, 0.85),
    ("C", 0, 0.85), ("C", 20, 0.90), ("C", 30, 0.98), ("C", 60, 1.13), ("C", 100, 1.26),
    ("D", 15, 1.03), ("D", 20, 1.08), ("D", 30, 1.16), ("D", 60, 1.31), ("D", 100, 1.43),
])
def test_kz_matches_asce_table(exposure, z, table):
    assert wind.kz(exposure, z) == pytest.approx(table, abs=0.01)


def test_velocity_pressure_hand_calc():
    # Risk II (117 mph), Exposure D, 15 ft, Kd 0.85: 0.00256 * 1.030 * 0.85 * 117^2 = 30.68 psf
    assert wind.velocity_pressure(117, "D", 15) == pytest.approx(30.68, abs=0.05)
    # Risk I (110 mph), Exposure C, 15 ft: 0.00256 * 0.849 * 0.85 * 110^2 = 22.35 psf
    assert wind.velocity_pressure(110, "C", 15) == pytest.approx(22.35, abs=0.05)


def test_table_1609_3_speeds():
    assert wind.BASIC_WIND_SPEED_MPH == {"I": 110, "II": 117, "III": 127, "IV": 132}


def make(rating, **kw):
    base = dict(key="t", name="Test", height_ft=10, risk_category="II", kd=0.85, g=0.85, cf=1.3,
                rating=rating, placeholder=False)
    base.update(kw)
    return Asset(**base)


def test_design_pressure_hand_calc():
    a = make({"pressure_psf": 50})
    # 30.68 * 0.85 * 1.3 = 33.90 psf
    assert a.design_pressure("D") == pytest.approx(33.90, abs=0.05)


def test_rating_by_speed_compares_like_for_like():
    # Rated 117 mph Exposure C, risk II: exactly at capacity in C, over in D
    a = make({"wind_speed_mph": 117, "exposure": "C"})
    assert wind.check(a, "C")["ratio"] == pytest.approx(1.0, abs=1e-3)
    d = wind.check(a, "D")
    assert d["result"] == "EXCEEDS"
    assert d["ratio"] == pytest.approx(wind.kz("D", 15) / wind.kz("C", 15), abs=1e-3)


def test_asd_rating_converted_to_ultimate():
    a = make({"pressure_psf": 18, "basis": "asd"})
    assert a.rated_pressure_psf == pytest.approx(30.0)


def test_verify_when_borderline_outcome_flips():
    a = make({"pressure_psf": 30})  # C 27.9 OK, D 33.9 over
    assert wind.check(a, "C")["result"] == "OK"
    assert wind.check(a, "C", alternate_exposure="D")["result"] == "VERIFY"   # near D
    assert wind.check(a, "D", alternate_exposure="C")["result"] == "VERIFY"   # edge of D
    strong = make({"pressure_psf": 50})
    assert wind.check(strong, "D", alternate_exposure="C")["result"] == "OK"  # passes either way


def test_bad_inputs():
    with pytest.raises(ValueError):
        make({"pressure_psf": 10}, risk_category="V")
    with pytest.raises(ValueError):
        make({})


def test_shipped_assets_load():
    assets = wind.load_assets()
    assert {"bus_shelter", "bus_stop_pole", "bus_stop_pole_epaper", "info_kiosk", "wayfinding_sign"} <= set(assets)
    still_placeholder = {k for k, a in assets.items() if a.placeholder}
    assert still_placeholder == {"bus_shelter", "info_kiosk", "wayfinding_sign"}


def test_bus_stop_pole_drawing_basis():
    """DOT drawing: designed for Exposure C; D needs foundation reinforcement (note 2)."""
    pole = wind.load_assets()["bus_stop_pole_epaper"]
    assert pole.source and "reinforcement" in pole.action_if_exceeds.lower()
    c = wind.check(pole, "C")
    assert c["result"] == "OK" and c["ratio"] == pytest.approx(1.0) and c["action"] is None
    d = wind.check(pole, "D")
    assert d["result"] == "EXCEEDS" and "bumper pipe" in d["action"]
    assert wind.check(pole, "B")["result"] == "OK"
    edge = wind.check(pole, "D", alternate_exposure="C")
    assert edge["result"] == "VERIFY" and edge["action"]
