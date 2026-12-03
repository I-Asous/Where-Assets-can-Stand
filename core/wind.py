"""Wind load screening per NYC Building Code §1609 / ASCE 7-16 (adopted by the 2022 NYC BC).

Velocity pressure (ASCE 7-16 Eq. 26.10-1):   qz = 0.00256 · Kz · Kzt · Kd · Ke · V²   [psf, V in mph]
Design pressure on the asset (Ch. 29):       p  = qz · G · Cf

This is a screening tool, not a structural design. Every input that a structural engineer
would normally pick (Kd, G, Cf, risk category, rated capacity) comes from assets.yaml.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

# NYC BC Table 1609.3: basic design wind speed (3-sec gust, 33 ft, Exposure C), ultimate
BASIC_WIND_SPEED_MPH = {"I": 110, "II": 117, "III": 127, "IV": 132}

# ASCE 7-16 Table 26.11-1: terrain exposure constants
TERRAIN = {
    "B": {"alpha": 7.0, "zg": 1200.0},
    "C": {"alpha": 9.5, "zg": 900.0},
    "D": {"alpha": 11.5, "zg": 700.0},
}
Z_MIN_FT = 15.0  # Kz is constant below 15 ft

ASD_FACTOR = 0.6  # ASCE 7-16 load combinations: ASD wind = 0.6 W

ASSETS_FILE = Path(__file__).with_name("assets.yaml")


def kz(exposure: str, height_ft: float) -> float:
    """Velocity pressure exposure coefficient (ASCE 7-16 Table 26.10-1 note formula)."""
    t = TERRAIN[exposure]
    z = min(max(height_ft, Z_MIN_FT), t["zg"])
    return 2.01 * (z / t["zg"]) ** (2.0 / t["alpha"])


def velocity_pressure(v_mph: float, exposure: str, height_ft: float, *, kd: float = 0.85,
                      kzt: float = 1.0, ke: float = 1.0) -> float:
    """qz in psf."""
    return 0.00256 * kz(exposure, height_ft) * kzt * kd * ke * v_mph**2


@dataclass(frozen=True)
class Asset:
    key: str
    name: str
    height_ft: float
    risk_category: str
    kd: float
    g: float
    cf: float
    rating: dict
    placeholder: bool = True
    notes: str = ""
    source: str = ""               # where the rating comes from (drawing, spec sheet, ...)
    action_if_exceeds: str = ""    # what the standard detail requires when the check fails
    # derived
    rated_pressure_psf: float = field(init=False)

    def __post_init__(self):
        if self.risk_category not in BASIC_WIND_SPEED_MPH:
            raise ValueError(f"{self.key}: risk_category must be one of {list(BASIC_WIND_SPEED_MPH)}")
        object.__setattr__(self, "rated_pressure_psf", self._rated_pressure())

    def design_pressure(self, exposure: str, *, kzt: float = 1.0) -> float:
        """Ultimate (strength-level) design pressure p = qz·G·Cf at this asset's height."""
        v = BASIC_WIND_SPEED_MPH[self.risk_category]
        return velocity_pressure(v, exposure, self.height_ft, kd=self.kd, kzt=kzt) * self.g * self.cf

    def _rated_pressure(self) -> float:
        """Rated capacity converted to an ultimate design pressure, so it compares 1:1."""
        r = self.rating
        if "wind_speed_mph" in r:
            # Product rated "for V mph, Exposure X": same shape factors, so convert through qz.
            q = velocity_pressure(r["wind_speed_mph"], r.get("exposure", "C"), self.height_ft, kd=self.kd)
            return q * self.g * self.cf
        if "pressure_psf" in r:
            p = float(r["pressure_psf"])
            return p / ASD_FACTOR if r.get("basis", "ultimate") == "asd" else p
        raise ValueError(f"{self.key}: rating needs wind_speed_mph or pressure_psf")


@lru_cache(maxsize=4)
def load_assets(path: Path = ASSETS_FILE) -> dict[str, Asset]:
    raw = yaml.safe_load(Path(path).read_text())
    return {k: Asset(key=k, **v) for k, v in raw["assets"].items()}


def check(asset: Asset, exposure: str, *, alternate_exposure: str | None = None) -> dict:
    """Compare design pressure to rated capacity.

    result:
      OK      demand <= capacity
      EXCEEDS demand >  capacity
      VERIFY  the location is borderline (alternate_exposure given) and the outcome flips
              between the mapped and the alternate category, so it needs a field check
    """
    demand = asset.design_pressure(exposure)
    cap = asset.rated_pressure_psf
    ratio = demand / cap
    result = "EXCEEDS" if ratio > 1.0 else "OK"
    alt = None
    if alternate_exposure and alternate_exposure != exposure:
        alt_demand = asset.design_pressure(alternate_exposure)
        alt = {"exposure": alternate_exposure, "pressure_psf": round(alt_demand, 2),
               "ratio": round(alt_demand / cap, 3)}
        if (alt_demand > cap) != (demand > cap):
            result = "VERIFY"
    return {
        "asset_type": asset.key,
        "asset_name": asset.name,
        "exposure": exposure,
        "risk_category": asset.risk_category,
        "wind_speed_mph": BASIC_WIND_SPEED_MPH[asset.risk_category],
        "height_ft": asset.height_ft,
        "kz": round(kz(exposure, asset.height_ft), 3),
        "pressure_psf": round(demand, 2),
        "capacity_psf": round(cap, 2),
        "ratio": round(ratio, 3),
        "result": result,
        "alternate": alt,
        "capacity_is_placeholder": asset.placeholder,
        "action": asset.action_if_exceeds or None if result in ("EXCEEDS", "VERIFY") else None,
        "source": asset.source or None,
    }
