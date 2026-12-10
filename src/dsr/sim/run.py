"""
One simulated year of design work under each design.

Every month the same projects arrive for every design. A design sizes their plants (the engineering calculation, the
surrogate in production, or the calculation for rooms the surrogate has not seen), engineers audit 5% of rooms by
hand, and the model team trains a candidate on everything calculated so far, defects included. What happens next is
the design: ship it on its average error, or gate it per climate and building type, shadow it on live projects for a
month, and roll back when live audits show undersizing. A shared benchmark, never seen by any design, scores every
promotion afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from dsr.lib.keyed import rng, tag, uniform
from dsr.model import FEATURES, SQFT, Surrogate, features, sizing_loss, targets, train
from dsr.world.physics import room_loads, select
from dsr.world.projects import Project, history, make_rooms, month_projects, open_at


@dataclass
class Table:
    """Every room a design has a physics answer for: features, targets, labels and role."""

    X: list = field(default_factory=list)
    Y: list = field(default_factory=list)
    clim: list = field(default_factory=list)
    btype: list = field(default_factory=list)
    role: list = field(default_factory=list)   # train | holdout | golden

    def add(self, X, Y, clim, btype, role) -> None:
        self.X.append(X)
        self.Y.append(Y)
        self.clim.append(np.asarray(clim))
        self.btype.append(np.asarray(btype))
        self.role.append(np.asarray(role))

    def get_many(self, roles: tuple):
        X, Y = np.concatenate(self.X), np.concatenate(self.Y)
        c, b, r = np.concatenate(self.clim), np.concatenate(self.btype), np.concatenate(self.role)
        idx = np.flatnonzero(np.isin(r, roles))
        return X[idx], Y[idx], c[idx], b[idx]

    def get(self, role: str, max_rows: int | None = None):
        X, Y = np.concatenate(self.X), np.concatenate(self.Y)
        c, b, r = np.concatenate(self.clim), np.concatenate(self.btype), np.concatenate(self.role)
        idx = np.flatnonzero(r == role)
        if max_rows:
            idx = idx[-max_rows:]
        return X[idx], Y[idx], c[idx], b[idx]


def roles(key: int, n: int, audited: np.ndarray, g: dict) -> np.ndarray:
    """Audited rooms split into the golden set and training; the rest of training keeps a holdout aside."""
    idx = np.arange(n)
    golden = audited & (uniform(tag("golden", key), idx) < g["golden_share"])
    hold = uniform(tag("holdout", key), idx) < g["holdout_share"]
    return np.where(golden, "golden", np.where(hold, "holdout", "train"))


def loss_of(model: Surrogate, X, Y, under: float) -> float:
    ph, pc = model.predict(X)
    th = np.expm1(Y[:, 0]) * 100
    tc = np.expm1(Y[:, 1]) * 100
    return sizing_loss(ph, pc, th, tc, under)


def sliced_ok(cand: Surrogate, prod: Surrogate, X, Y, clim, btype, gates: dict) -> tuple[bool, list]:
    """Every climate x building-type slice with enough golden rooms: the candidate may not be worse by more than the tolerance."""
    bad = []
    for key in sorted(set(zip(clim.tolist(), btype.tolist()))):
        m = (clim == key[0]) & (btype == key[1])
        if m.sum() < gates["min_slice_rows"]:
            continue
        lc = loss_of(cand, X[m], Y[m], gates["under_weight"])
        lp = loss_of(prod, X[m], Y[m], gates["under_weight"])
        if lc > lp + gates["slice_tolerance"]:
            bad.append(f"{key[0]}/{key[1]}")
    return not bad, bad


def benchmark(world: dict, split: str, year: int, month: int, n: int) -> dict:
    """Evaluation only: a truth sample for every open climate x building type."""
    r = rng("benchmark", world["seeds"][split], year, month)
    out = {}
    for c in open_at(world["climates"], month):
        for b in open_at(world["building_types"], month):
            rooms = make_rooms(world, r, n, c, b)
            h, cool, _ = room_loads(rooms, world["internal_temp"])
            out[(c, b)] = (features(rooms), targets(np.maximum(h, 0), cool))
    return out


def regressed(new: Surrogate, old: Surrogate, bench: dict, reg: dict, under: float, served=None) -> bool:
    """Scored only where the new model would actually serve: a design with fallback never serves out-of-distribution rooms."""
    for (clim, _), (X, Y) in bench.items():
        if served is not None:
            keep = served(new, X, clim)
            if keep.sum() < 10:
                continue
            X, Y = X[keep], Y[keep]
        a, b = loss_of(new, X, Y, under), loss_of(old, X, Y, under)
        if b < reg["usable_loss"] and a > b * (1 + reg["relative"]) and a > b + reg["absolute"]:
            return True
    return False


def calibration(model: Surrogate, table: Table, min_rows: int, clip: tuple) -> dict:
    """Per climate x building type: the median ratio of physics to surrogate on the golden set (bias correction)."""
    X, Y, c, b = table.get("golden")
    if not len(X):
        return {}
    ph, pc = model.predict(X)
    th, tc = np.expm1(Y[:, 0]) * 100, np.expm1(Y[:, 1]) * 100
    out = {}
    for key in set(zip(c.tolist(), b.tolist())):
        m = (c == key[0]) & (b == key[1])
        if m.sum() >= min_rows:
            rh = np.median(th[m].sum() / max(ph[m].sum(), 1.0))
            rc = np.median(tc[m].sum() / max(pc[m].sum(), 1.0))
            out[key] = (float(np.clip(rh, *clip)), float(np.clip(rc, *clip)))
    return out


def candidate_data(table: Table, world: dict, defect: str, key: int):
    X, Y, c, _ = table.get("train", world["candidates"]["max_rows"])
    if defect == "overfit_home":
        m = np.isin(c, world["projects"]["home_markets"])
        X, Y, c = X[m], Y[m], c[m]
    if defect == "unit_bug":
        X = X.copy()
        hit = uniform(tag("unit", key), np.arange(len(X))) < 0.3
        X[hit, FEATURES.index("facade_ratio")] *= SQFT
    return X, Y, c


def run_year(world: dict, platform: dict, split: str, year: int) -> dict:
    g, costs = platform["gates"], platform["costs"]
    under = g["under_weight"]
    cand_cfg = world["candidates"]
    seed = world["seeds"][split]

    # Shared world: history, monthly projects, audits, candidate defects, benchmark.
    hist = history(world, split, year)
    months = [month_projects(world, split, year, m) for m in range(world["months"])]
    rc = rng("candidates", seed, year)
    defects = list(cand_cfg["defects"])
    plan = [(defects[int(rc.choice(len(defects), p=list(cand_cfg["defects"].values())))], int(rc.choice(cand_cfg["hidden"]))) for _ in range(world["months"])]
    bench = [benchmark(world, split, year, m, platform["benchmark_rooms_per_slice"]) for m in range(world["months"])]

    def project_rows(p: Project, audited: np.ndarray):
        X, Y = features(p.rooms), targets(p.heat_w, p.cool_w)
        return X, Y, roles(tag("rows", seed, p.pid), len(X), audited, g)

    hist_tables = []
    for p in hist:
        X, Y, ro = project_rows(p, np.zeros(len(p.heat_w), bool))
        hist_tables.append((X, Y, p.climate, p.btype, ro))

    def fresh_table() -> Table:
        t = Table()
        for X, Y, c, b, ro in hist_tables:
            t.add(X, Y, [c] * len(X), [b] * len(X), ro)
        return t

    t0 = fresh_table()
    X0, Y0, c0 = candidate_data(t0, world, "none", 0)
    first = train(X0, Y0, c0.tolist(), {**cand_cfg, "hidden": cand_cfg["hidden"][0]}, tag("train", seed, year, -1) % 2**32, 1)

    out = {}
    for name, d in platform["designs"].items():
        m = {k: 0.0 for k in ("undersized", "undersized_new", "oversize_kw", "engineer_hours", "physics_rooms", "surrogate_rooms",
                              "fallback_rooms", "audit_rooms", "rooms", "promotions", "regressions", "rollbacks", "candidates",
                              "blocked_by_gate", "blocked_by_shadow", "bad_months", "served_loss_sum", "served_loss_new_sum",
                              "served_new_rooms", "projects", "decision_checks")}  # fmt: skip
        by_slice: dict = {}
        fb = platform["fallback"]

        def in_dist(model: Surrogate, X: np.ndarray, clim: str) -> np.ndarray:
            if model.climates.get(clim, 0) < fb["min_climate_rows"]:
                return np.zeros(len(X), bool)
            return model.distance(X) <= fb["chi2"]

        served_rule = in_dist if d.get("fallback") else None
        table = fresh_table() if d["surrogate"] else None
        prod = first
        history_stack: list[Surrogate] = []
        shadow: Surrogate | None = None
        bad_version = False
        version = 1
        calib: dict = {}
        log: list = []
        monthly_fallback = [0.0] * world["months"]
        monthly_rooms = [0.0] * world["months"]
        for month, projects in enumerate(months):
            audit_X, audit_Y, audit_c, audit_b = [], [], [], []
            for p in projects:
                n = len(p.heat_w)
                m["rooms"] += n
                m["projects"] += 1
                X = features(p.rooms)
                audited = uniform(tag("audit", seed, p.pid), np.arange(n)) < world["audit_share"]
                if not d["surrogate"]:
                    heat, cool = p.heat_w, p.cool_w
                    phys = np.ones(n, bool)
                else:
                    ph, pc = prod.predict(X)
                    if d.get("calibrate"):
                        fh, fc = calib.get((p.climate, p.btype), (1.0, 1.0))
                        ph, pc = ph * fh, pc * fc
                    phys = np.zeros(n, bool)
                    if d["fallback"]:
                        phys = ~in_dist(prod, X, p.climate)
                    heat = np.where(phys, p.heat_w, ph)
                    cool = np.where(phys, p.cool_w, pc)
                    served = ~phys
                    if served.any():
                        lo = sizing_loss(ph[served], pc[served], p.heat_w[served], p.cool_w[served], under)
                        m["served_loss_sum"] += lo * served.sum()
                        if p.climate not in world["projects"]["home_markets"]:
                            m["served_loss_new_sum"] += lo * served.sum()
                            m["served_new_rooms"] += served.sum()
                # The firm's sizing rule, whoever produced the room loads: heating sums, cooling takes a diversity factor.
                heat_kw = float(heat.sum() / 1000)
                cool_kw = float(world["plant"]["diversity"] * cool.sum() / 1000)
                cat, margin = world["plant"]["catalogue_kw"], world["plant"]["margin"]
                # Decision check: where the surrogate's uncertainty could change the unit chosen, calculate the building.
                if d.get("decision_check") and not phys.all():
                    band = platform["decision_check"]["band"]
                    near = False
                    for kw in (heat_kw, cool_kw):
                        lo, hi = select(cat, np.array([kw * (1 - band)]), margin)[0], select(cat, np.array([kw * (1 + band)]), margin)[0]
                        near |= lo != hi
                    if near:
                        m["decision_checks"] += 1
                        phys = np.ones(n, bool)
                        heat, cool = p.heat_w, p.cool_w
                        heat_kw = float(heat.sum() / 1000)
                        cool_kw = float(world["plant"]["diversity"] * cool.sum() / 1000)
                sl = by_slice.setdefault(f"{p.climate}/{p.btype}", {"projects": 0, "undersized": 0, "oversize_kw": 0.0, "surrogate_share": 0.0})
                sl["projects"] += 1
                sl["surrogate_share"] += float((~phys).mean())
                for pred_kw, true_kw in ((heat_kw, p.heat_need_kw), (cool_kw, p.cool_need_kw)):
                    chosen, right = select(cat, np.array([pred_kw]), margin)[0], select(cat, np.array([true_kw]), margin)[0]
                    if chosen < true_kw:
                        m["undersized"] += 1
                        m["undersized_new"] += p.climate not in world["projects"]["home_markets"]
                        sl["undersized"] += 1
                    m["oversize_kw"] += max(0.0, chosen - right)
                    sl["oversize_kw"] += max(0.0, chosen - right)
                n_phys = int(phys.sum())
                n_audit = int((audited & ~phys).sum()) if d["surrogate"] else 0
                m["physics_rooms"] += n_phys
                monthly_fallback[month] += n_phys if d["surrogate"] else 0
                monthly_rooms[month] += n
                m["fallback_rooms"] += n_phys if d["surrogate"] else 0
                m["surrogate_rooms"] += n - n_phys
                m["audit_rooms"] += n_audit
                m["engineer_hours"] += (n_phys + n_audit) * costs["physics_hours_per_room"] + (n - n_phys) * costs["review_hours_per_room"]
                if d["surrogate"]:
                    Y = targets(p.heat_w, p.cool_w)
                    keep = phys | audited
                    ro = roles(tag("rows", seed, p.pid), n, audited & ~phys, g)
                    table.add(X[keep], Y[keep], [p.climate] * int(keep.sum()), [p.btype] * int(keep.sum()), ro[keep])
                    a = audited & ~phys
                    audit_X.append(X[a])
                    audit_Y.append(Y[a])
                    audit_c += [p.climate] * int(a.sum())
                    audit_b += [p.btype] * int(a.sum())
            if not d["surrogate"]:
                continue
            m["bad_months"] += bad_version
            AX, AY = np.concatenate(audit_X), np.concatenate(audit_Y)
            Ac = np.array(audit_c)

            # Shadow: last month's candidate against production on this month's audited live rooms.
            if shadow is not None:
                ok = loss_of(shadow, AX, AY, under) <= loss_of(prod, AX, AY, under) + platform["shadow"]["tolerance"]
                if ok and d["gate"] == "sliced":
                    for c in sorted(set(Ac.tolist())):
                        mm = Ac == c
                        if mm.sum() >= 10 and loss_of(shadow, AX[mm], AY[mm], under) > loss_of(prod, AX[mm], AY[mm], under) + platform["shadow"]["tolerance"]:
                            ok = False
                if ok:
                    bad_version = regressed(shadow, prod, bench[month], platform["regression"], under, served_rule)
                    m["regressions"] += bad_version
                    log.append({"month": month, "version": shadow.version, "defect": shadow.defect, "event": "promoted after shadow", "regression": bool(bad_version)})
                    history_stack.append(prod)
                    prod = shadow
                    m["promotions"] += 1
                else:
                    m["blocked_by_shadow"] += 1
                    log.append({"month": month, "version": shadow.version, "defect": shadow.defect, "event": "stopped in shadow", "regression": False})
                shadow = None

            # Monitoring: live audits show production undersizing: roll back.
            if d["monitor"] and len(AX) >= platform["monitor"]["min_rooms"] and history_stack:
                if loss_of(prod, AX, AY, under) > platform["monitor"]["rollback_loss"]:
                    prev = history_stack.pop()
                    if loss_of(prev, AX, AY, under) < loss_of(prod, AX, AY, under):
                        log.append({"month": month, "version": prod.version, "defect": prod.defect, "event": "rolled back", "regression": False})
                        prod = prev
                        bad_version = False
                        m["rollbacks"] += 1
                    else:
                        history_stack.append(prev)

            if d.get("calibrate"):
                cc = platform["calibration"]
                calib = calibration(prod, table, cc["min_rows"], tuple(cc["clip"]))

            # This month's candidate.
            defect, hidden = plan[month]
            CX, CY, cc = candidate_data(table, world, defect, tag("unit", seed, year, month))
            version += 1
            cand = train(CX, CY, cc.tolist(), {**cand_cfg, "hidden": hidden}, tag("train", seed, year, month) % 2**32, version, defect, month)
            m["candidates"] += 1
            HX, HY, _, _ = table.get("holdout", g["holdout_recent_rows"])
            passed = loss_of(cand, HX, HY, under) <= loss_of(prod, HX, HY, under) + g["global_tolerance"]
            if passed and d["gate"] == "sliced":
                GX, GY, gc, gb = table.get_many(("golden", "holdout"))
                passed, _ = sliced_ok(cand, prod, GX, GY, gc, gb, g)
            if not passed:
                m["blocked_by_gate"] += 1
                log.append({"month": month, "version": cand.version, "defect": defect, "event": "stopped at the gate", "regression": False})
                continue
            if d["shadow"]:
                shadow = cand
                continue
            bad_version = regressed(cand, prod, bench[min(month + 1, len(bench) - 1)], platform["regression"], under, served_rule)
            m["regressions"] += bad_version
            log.append({"month": month, "version": cand.version, "defect": defect, "event": "promoted", "regression": bool(bad_version)})
            history_stack.append(prod)
            prod = cand
            m["promotions"] += 1

        cost = (
            m["engineer_hours"] * costs["engineer_hour_eur"]
            + m["undersized"] * costs["undersized_plant_eur"]
            + m["oversize_kw"] * costs["oversize_eur_per_kw"]
            + m["candidates"] * costs["training_run_eur"]
            + (costs["platform_eur"] if d["surrogate"] and (d["fallback"] or d["shadow"]) else costs["adhoc_eur"] if d["surrogate"] else 0)
        )
        m["cost_eur"] = cost
        m["by_slice"] = by_slice
        m["log"] = log
        m["monthly_fallback_share"] = [f / max(r_, 1) for f, r_ in zip(monthly_fallback, monthly_rooms)]
        m["tco2"] = m["oversize_kw"] * costs["oversize_tco2_per_kw"]
        m["served_loss"] = m["served_loss_sum"] / max(m["surrogate_rooms"], 1)
        m["served_loss_new"] = m["served_loss_new_sum"] / max(m["served_new_rooms"], 1)
        out[name] = m
    return out
