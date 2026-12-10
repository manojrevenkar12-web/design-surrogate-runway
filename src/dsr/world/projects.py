"""
Design projects as they arrive: a market (climate), a building type, and rooms with their geometry and fabric.
New markets and building types open during the year, which is where a surrogate trained on yesterday's projects
goes wrong. Every draw is keyed (lib/keyed.py), so every design sees exactly the same projects.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from dsr.lib.keyed import rng
from dsr.world.physics import Rooms, room_loads


@dataclass
class Project:
    pid: str
    month: int
    climate: str
    btype: str
    rooms: Rooms
    heat_w: np.ndarray        # true peak heating per room
    cool_w: np.ndarray        # true peak cooling per room
    heat_need_kw: float       # true building heating need
    cool_need_kw: float       # true coincident building cooling need


def open_at(table: dict, month: int) -> list[str]:
    return [k for k, v in table.items() if v["opens"] <= month]


def make_rooms(world: dict, r: np.random.Generator, n: int, climate: str, btype: str) -> Rooms:
    rc, c, b = world["room"], world["climates"][climate], world["building_types"][btype]

    def u(key, size=n):
        lo, hi = rc[key]
        return r.uniform(lo, hi, size)

    # Fabric is a project decision (one specification), rooms vary a little around it.
    spec = {k: u(k, 1)[0] for k in ("u_wall", "u_window", "shgc", "ach", "mass")}
    jitter = lambda k: np.clip(spec[k] * r.uniform(0.9, 1.1, n), *rc[k])
    return Rooms(
        area=u("area"),
        height=np.full(n, u("height", 1)[0]),
        facade_ratio=u("facade_ratio"),
        wwr=np.full(n, u("wwr", 1)[0]) * r.uniform(0.85, 1.15, n),
        u_wall=jitter("u_wall"),
        u_window=jitter("u_window"),
        shgc=jitter("shgc"),
        ach=jitter("ach"),
        mass=jitter("mass"),
        orient=r.integers(0, 4, n),
        occ_m2=np.full(n, b["occ_m2"]) * r.uniform(0.8, 1.25, n),
        equip=np.full(n, float(b["equip"])) * r.uniform(0.8, 1.25, n),
        light=np.full(n, float(b["light"])),
        vent_lps=np.full(n, float(b["vent_lps"])),
        hours=np.full(n, float(b["hours"])),
        winter=np.full(n, float(c["winter"])),
        summer=np.full(n, float(c["summer"])),
        solar=np.full(n, float(c["solar"])),
        humid=np.full(n, float(c["humid"])),
    )


def make_project(world: dict, r: np.random.Generator, pid: str, month: int, climate: str, btype: str) -> Project:
    n = int(r.integers(world["projects"]["rooms"][0], world["projects"]["rooms"][1] + 1))
    rooms = make_rooms(world, r, n, climate, btype)
    heat, cool, profile = room_loads(rooms, world["internal_temp"])
    heat = np.maximum(heat, 0.0)
    return Project(pid, month, climate, btype, rooms, heat, cool, float(heat.sum() / 1000), float(profile.sum(axis=1).max() / 1000))


def month_projects(world: dict, split: str, year: int, month: int) -> list[Project]:
    r = rng("projects", world["seeds"][split], year, month)
    home = world["projects"]["home_markets"]
    markets = open_at(world["climates"], month)
    new = [m for m in markets if m not in home]
    types = open_at(world["building_types"], month)
    w = np.array([world["building_types"][t]["weight"] for t in types])
    out = []
    for k in range(world["projects"]["per_month"]):
        if new and r.uniform() < world["projects"]["new_market_share"]:
            climate = new[int(r.integers(len(new)))]
        else:
            climate = home[int(r.integers(len(home)))]
        btype = types[int(r.choice(len(types), p=w / w.sum()))]
        out.append(make_project(world, r, f"{split}-y{year}-m{month:02d}-p{k:02d}", month, climate, btype))
    return out


def history(world: dict, split: str, year: int) -> list[Project]:
    """Projects engineers calculated by hand before the first surrogate: home markets, offices and homes."""
    r = rng("history", world["seeds"][split], year)
    home = world["projects"]["home_markets"]
    return [
        make_project(world, r, f"{split}-y{year}-h{k:03d}", -1, home[int(r.integers(len(home)))], ["office", "residential"][int(r.integers(2))])
        for k in range(world["history_projects"])
    ]
