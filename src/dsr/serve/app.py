"""
The sizing service: room loads from the production surrogate, out-of-distribution rooms and decision-sensitive
buildings sent to the engineering calculation, plant units chosen, and every route counted for Prometheus.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from pathlib import Path

import numpy as np
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from dsr.model import Surrogate, features
from dsr.registry import GateRefused, Registry
from dsr.world.physics import Rooms, room_loads, select

ROOT = Path(__file__).resolve().parents[3]
CONF = Path(os.environ.get("DSR_CONFIG", ROOT / "configs"))
WORLD = yaml.safe_load((CONF / "world.yml").read_text())
PLATFORM = yaml.safe_load((CONF / "platform.yml").read_text())
SEED = Path(os.environ.get("DSR_SEED_MODEL", ROOT / "deploy/model/v1.json"))
REG = Registry(Path(os.environ.get("DSR_REGISTRY", "/tmp/dsr-registry")))
if REG.index["production"] is None and SEED.exists():
    REG.bootstrap(Surrogate.from_json(json.loads(SEED.read_text())), "trained on hand-calculated history")

log = logging.getLogger("dsr")
logging.basicConfig(level=logging.INFO, format="%(message)s")
ROOMS = Counter("dsr_rooms_total", "Rooms sized, by route", ["route"])
CHECKS = Counter("dsr_decision_checks_total", "Buildings calculated by hand because the unit chosen was uncertain")
PROMOTIONS = Counter("dsr_promotions_total", "Registry promotions", ["stage"])
REFUSED = Counter("dsr_promotions_refused_total", "Promotions refused by a gate")
LATENCY = Histogram("dsr_size_seconds", "Sizing request latency")

app = FastAPI(title="design-surrogate-runway", version="1.0.0")


class Room(BaseModel):
    area: float = Field(gt=0, le=2000)
    height: float = Field(gt=1.5, le=10)
    facade_ratio: float = Field(ge=0, le=5)
    wwr: float = Field(ge=0, le=1)
    u_wall: float = Field(gt=0, le=3)
    u_window: float = Field(gt=0, le=6)
    shgc: float = Field(gt=0, le=1)
    ach: float = Field(ge=0, le=5)
    mass: float = Field(ge=0, le=1)
    orient: int = Field(ge=0, le=3)


class Project(BaseModel):
    climate: str
    building_type: str
    rooms: list[Room] = Field(min_length=1, max_length=5000)


def to_rooms(p: Project) -> Rooms:
    if p.climate not in WORLD["climates"] or p.building_type not in WORLD["building_types"]:
        raise HTTPException(422, f"unknown climate {p.climate!r} or building type {p.building_type!r}")
    c, b = WORLD["climates"][p.climate], WORLD["building_types"][p.building_type]
    cols = {k: np.array([getattr(r, k) for r in p.rooms], dtype=float) for k in Room.model_fields}
    n = len(p.rooms)
    full = lambda v: np.full(n, float(v))
    return Rooms(
        **{k: cols[k] for k in ("area", "height", "facade_ratio", "wwr", "u_wall", "u_window", "shgc", "ach", "mass")},
        orient=cols["orient"].astype(int),
        occ_m2=full(b["occ_m2"]), equip=full(b["equip"]), light=full(b["light"]), vent_lps=full(b["vent_lps"]), hours=full(b["hours"]),
        winter=full(c["winter"]), summer=full(c["summer"]), solar=full(c["solar"]), humid=full(c["humid"]),
    )  # fmt: skip


@app.middleware("http")
async def trace(request: Request, call_next):
    tid = request.headers.get("x-trace-id", uuid.uuid4().hex[:16])
    t = time.perf_counter()
    resp = await call_next(request)
    resp.headers["x-trace-id"] = tid
    log.info(json.dumps({"trace": tid, "path": request.url.path, "status": resp.status_code, "ms": round(1000 * (time.perf_counter() - t), 1)}))
    return resp


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/readyz")
def readyz():
    if REG.production() is None:
        raise HTTPException(503, "no production model")
    return {"ok": True, "model": REG.index["production"]}


@app.post("/v1/size")
def size(p: Project):
    with LATENCY.time():
        model = REG.production()
        if model is None:
            raise HTTPException(503, "no production model")
        rooms = to_rooms(p)
        X = features(rooms)
        fb = PLATFORM["fallback"]
        ood = (model.distance(X) > fb["chi2"]) | (model.climates.get(p.climate, 0) < fb["min_climate_rows"])
        ph, pc = model.predict(X)
        calc_h, calc_c, _ = room_loads(rooms, WORLD["internal_temp"])
        calc_h = np.maximum(calc_h, 0)
        heat = np.where(ood, calc_h, ph)
        cool = np.where(ood, calc_c, pc)
        cat, margin, div = WORLD["plant"]["catalogue_kw"], WORLD["plant"]["margin"], WORLD["plant"]["diversity"]
        band = PLATFORM["decision_check"]["band"]
        needs = [heat.sum() / 1000, div * cool.sum() / 1000]
        checked = any(select(cat, np.array([k * (1 - band)]), margin)[0] != select(cat, np.array([k * (1 + band)]), margin)[0] for k in needs)
        route = np.where(ood, "calculation_ood", "surrogate")
        if checked and not ood.all():
            heat, cool, route = calc_h, calc_c, np.full(len(heat), "calculation_decision_check")
            needs = [heat.sum() / 1000, div * cool.sum() / 1000]
            CHECKS.inc()
        for r_ in np.unique(route):
            ROOMS.labels(r_).inc(int((route == r_).sum()))
        units = [float(select(cat, np.array([k]), margin)[0]) for k in needs]
        return {
            "model": model.version,
            "rooms": [{"heat_w": round(float(h), 1), "cool_w": round(float(c), 1), "route": str(r_)} for h, c, r_ in zip(heat, cool, route)],
            "building": {"heat_kw": round(float(needs[0]), 1), "cool_kw": round(float(needs[1]), 1), "heating_unit_kw": units[0], "cooling_unit_kw": units[1]},
            "decision_check": bool(checked),
            "out_of_distribution_rooms": int(ood.sum()),
        }


class Evidence(BaseModel):
    kind: str
    value: dict


@app.get("/v1/models")
def models():
    return REG.index


@app.post("/v1/models/{version}/evidence")
def evidence(version: int, e: Evidence):
    if str(version) not in REG.index["versions"]:
        raise HTTPException(404, f"no version {version}")
    REG.record(version, e.kind, e.value)
    return REG.index["versions"][str(version)]


class Promotion(BaseModel):
    to: str
    actor: str


@app.post("/v1/models/{version}/promote")
def promote(version: int, body: Promotion):
    if str(version) not in REG.index["versions"]:
        raise HTTPException(404, f"no version {version}")
    try:
        entry = REG.promote(version, body.to, body.actor)
    except GateRefused as e:
        REFUSED.inc()
        raise HTTPException(409, str(e)) from e
    PROMOTIONS.labels(body.to).inc()
    return entry


@app.post("/v1/rollback")
def rollback(body: Promotion):
    v = REG.rollback(body.actor)
    if v is None:
        raise HTTPException(409, "nothing to roll back to")
    return {"production": v}


@app.post("/v1/models")
def register(model: dict):
    try:
        m = Surrogate.from_json(model["model"])
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(422, f"not a surrogate: {e}") from e
    return {"version": REG.register(m, model.get("fingerprint", {}))}


@app.get("/metrics")
def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
