"""
The engineering calculation: peak heating and cooling loads per room, and the plant each building needs.

Heating is a steady-state design-day heat loss: fabric conduction, ventilation after heat recovery and infiltration.
Cooling is an hourly design-day simulation over two days (the second one is reported): conduction against a daily
outdoor temperature swing, solar gains through the glazing by facade orientation, occupants (sensible and latent),
equipment and lighting on the room's schedule, ventilation, and thermal mass that delays and flattens the radiant part.
The building's cooling plant is sized on the coincident hourly peak, not the sum of room peaks.

This is what engineers run (and review) for every room today, and what the surrogates learn to approximate.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

AIR_VOL_HEAT = 1200.0      # J/m3K
HEAT_RECOVERY = 0.7
INFIL_FACTOR = 0.33        # W per (m3 * ACH * K)
OCC_SENSIBLE = 75.0        # W per person
OCC_LATENT = 55.0          # W per person at full humidity
LATENT_VENT = 3000.0       # W per m3/s at full humidity
SOLAR_PEAK_HOUR = np.array([12.0, 9.0, 12.0, 16.0])   # N (diffuse only), E, S, W
SOLAR_DIRECT = np.array([0.25, 1.0, 0.85, 1.0])


@dataclass
class Rooms:
    """Arrays of equal length, one entry per room."""

    area: np.ndarray
    height: np.ndarray
    facade_ratio: np.ndarray
    wwr: np.ndarray
    u_wall: np.ndarray
    u_window: np.ndarray
    shgc: np.ndarray
    ach: np.ndarray
    mass: np.ndarray
    orient: np.ndarray       # 0 N, 1 E, 2 S, 3 W
    occ_m2: np.ndarray
    equip: np.ndarray
    light: np.ndarray
    vent_lps: np.ndarray
    hours: np.ndarray
    winter: np.ndarray
    summer: np.ndarray
    solar: np.ndarray
    humid: np.ndarray

    def __len__(self) -> int:
        return len(self.area)

    def take(self, idx) -> Rooms:
        return Rooms(**{k: getattr(self, k)[idx] for k in self.__dataclass_fields__})

    @staticmethod
    def concat(parts: list[Rooms]) -> Rooms:
        return Rooms(**{k: np.concatenate([getattr(p, k) for p in parts]) for k in Rooms.__dataclass_fields__})


def heating_peak(r: Rooms, t_in: float) -> np.ndarray:
    facade = r.facade_ratio * r.area
    window = r.wwr * facade
    wall = facade - window
    dt = t_in - r.winter
    fabric = (r.u_wall * wall + r.u_window * window) * dt
    occupants = r.area / r.occ_m2
    q = r.vent_lps * occupants / 1000.0
    vent = AIR_VOL_HEAT * q * dt * (1 - HEAT_RECOVERY)
    infil = INFIL_FACTOR * r.ach * r.area * r.height * dt
    return fabric + vent + infil


def cooling_profile(r: Rooms, t_in: float) -> np.ndarray:
    """(48, rooms) hourly cooling load over two identical design days; thermal mass carries over from day one."""
    facade = r.facade_ratio * r.area
    window = r.wwr * facade
    wall = facade - window
    occupants = r.area / r.occ_m2
    q = r.vent_lps * occupants / 1000.0
    start = 8.0
    tau = 1.0 + 6.0 * r.mass                       # hours
    alpha = 1.0 - np.exp(-1.0 / tau)
    radiant_frac = 0.3 + 0.4 * r.mass
    store = np.zeros(len(r))
    out = np.zeros((48, len(r)))
    for k in range(48):
        h = k % 24
        t_out = r.summer - 9.0 * (0.5 + 0.5 * np.cos(2 * np.pi * (h - 15.0) / 24.0)) * (1.0 - 0.6 * r.humid)
        peak = SOLAR_PEAK_HOUR[r.orient]
        sun = np.clip(np.cos(np.pi * (h - peak) / 10.0), 0.0, None) * ((h >= 6) & (h <= 20))
        irr = r.solar * SOLAR_DIRECT[r.orient] * sun + 0.12 * r.solar * ((h >= 6) & (h <= 20))
        solar = window * r.shgc * irr
        occupied = ((h >= start) & (h < start + r.hours)) | (r.hours >= 24)
        internal = occupied * (occupants * (OCC_SENSIBLE + OCC_LATENT * r.humid) + (r.equip + r.light) * r.area)
        conduction = (r.u_wall * wall + r.u_window * window) * (t_out - t_in)
        vent = occupied * (AIR_VOL_HEAT * q * (t_out - t_in) * (1 - 0.5 * HEAT_RECOVERY) + LATENT_VENT * q * r.humid)
        infil = INFIL_FACTOR * r.ach * r.area * r.height * (t_out - t_in)
        radiant = radiant_frac * (solar + internal)
        store = store + alpha * (radiant - store)
        out[k] = np.maximum(conduction + vent + infil + (1 - radiant_frac) * (solar + internal) + store, 0.0)
    return out


def room_loads(r: Rooms, internal: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Peak heating (W), peak cooling (W) and the second design day's hourly cooling profile (24, rooms)."""
    heat = heating_peak(r, internal["winter"])
    prof = cooling_profile(r, internal["summer"])[24:]
    return heat, prof.max(axis=0), prof


def select(catalogue: list[float], need_kw: np.ndarray, margin: float) -> np.ndarray:
    """The smallest catalogue unit that covers the need with the margin (the largest, repeated, beyond the range)."""
    cat = np.asarray(catalogue, dtype=float)
    target = need_kw * (1 + margin)
    idx = np.searchsorted(cat, target)
    over = idx >= len(cat)
    units = np.ceil(target / cat[-1])
    return np.where(over, units * cat[-1], cat[np.minimum(idx, len(cat) - 1)])
