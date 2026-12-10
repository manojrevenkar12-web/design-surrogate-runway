"""Every design over the same simulated years; means per year, year-by-year comparisons and derived figures."""

from __future__ import annotations

import time

import numpy as np

from dsr.sim.run import run_year

KEYS = [
    "undersized", "undersized_new", "oversize_kw", "tco2", "engineer_hours", "physics_rooms", "surrogate_rooms", "fallback_rooms",
    "audit_rooms", "decision_checks", "promotions", "regressions", "rollbacks", "candidates", "blocked_by_gate",
    "blocked_by_shadow", "bad_months", "served_loss", "served_loss_new", "cost_eur", "rooms", "projects",
]  # fmt: skip


def run_split(world: dict, platform: dict, split: str) -> dict:
    t0 = time.perf_counter()
    years = [run_year(world, platform, split, y) for y in range(world["years"])]
    names = list(platform["designs"])
    lead = platform["lead"]
    designs = {}
    for n in names:
        per = {k: [y[n][k] for y in years] for k in KEYS}
        d = {k: float(np.mean(v)) for k, v in per.items()}
        d["undersized_per_year"] = d.pop("undersized")
        d["net_eur"] = -d["cost_eur"]
        d["surrogate_share"] = d["surrogate_rooms"] / d["rooms"]
        d["years_with_undersizing"] = int(sum(v > 0 for v in per["undersized"]))
        d["per_year"] = {k: per[k] for k in ("undersized", "engineer_hours", "cost_eur", "regressions")}
        d["monthly_fallback_share"] = np.mean([y[n]["monthly_fallback_share"] for y in years], axis=0).round(4).tolist()
        designs[n] = d
    compare = {}
    for n in names:
        if n == lead:
            continue
        a, b = years, years
        compare[f"{lead}_vs_{n}"] = {
            "cost_gain_eur": designs[n]["cost_eur"] - designs[lead]["cost_eur"],
            "years_cheaper": int(sum(y[lead]["cost_eur"] < y[n]["cost_eur"] for y in a)),
            "years_fewer_undersized": int(sum(y[lead]["undersized"] <= y[n]["undersized"] for y in b)),
        }
    L, P = designs[lead], designs["always_physics"]
    rate = platform["costs"]["engineer_hour_eur"]
    # Break-even: the engineering hours per room at which the lead design costs the same as calculating every room.
    phys_rooms_saved = P["physics_rooms"] - L["physics_rooms"] - L["audit_rooms"]
    other = (L["cost_eur"] - L["engineer_hours"] * rate) - (P["cost_eur"] - P["engineer_hours"] * rate)
    review = L["surrogate_rooms"] * platform["costs"]["review_hours_per_room"] * rate
    derived = {
        "hours_saved_share": 1 - L["engineer_hours"] / P["engineer_hours"],
        "hours_saved": P["engineer_hours"] - L["engineer_hours"],
        "undersized_ratio_vs_average": L["undersized_per_year"] / max(designs["ship_on_average"]["undersized_per_year"], 1e-9),
        "cost_vs_physics_eur": L["cost_eur"] - P["cost_eur"],
        "break_even_hours_per_room": (other + review) / (phys_rooms_saved * rate) if phys_rooms_saved > 0 else None,
        "regressions_saved_by_slices": designs["platform_no_slices"]["regressions"] - L["regressions"],
    }
    rooms = float(np.mean([sum(y[names[0]]["rooms"] for _ in [0]) for y in years]))
    return {
        "split": split,
        "seed": world["seeds"][split],
        "years": world["years"],
        "projects": float(np.mean([y[names[0]]["projects"] for y in years])),
        "rooms": rooms,
        "designs": designs,
        "compare": compare,
        "derived": derived,
        "seconds": round(time.perf_counter() - t0, 1),
    }
