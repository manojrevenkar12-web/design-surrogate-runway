"""
The surrogate: a small neural network that predicts a room's peak heating and cooling loads from its geometry,
fabric, use and climate, plus what it needs in production: the feature contract, its training distribution (for
out-of-distribution detection) and the loss the release gates use, which punishes undersizing three times harder
than oversizing because an undersized plant is a redesign, an oversized one is wasted material and carbon.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from dsr.world.physics import Rooms

FEATURES = [
    "log_area", "height", "facade_ratio", "wwr", "u_wall", "u_window", "shgc", "ach", "mass",
    "orient_n", "orient_e", "orient_s", "orient_w", "occ_density", "equip", "light", "vent_lps", "hours",
    "winter", "summer", "solar", "humid",
]  # fmt: skip
STALE = ["ach", "vent_lps"]          # the columns a broken feature join loses
SQFT = 10.7639
MAX_W_PER_M2 = 600.0                 # output guard: no room needs more than this; anything above is extrapolation


def features(r: Rooms) -> np.ndarray:
    o = np.eye(4)[r.orient]
    return np.column_stack(
        [np.log(r.area), r.height, r.facade_ratio, r.wwr, r.u_wall, r.u_window, r.shgc, r.ach, r.mass, o,
         1.0 / r.occ_m2, r.equip, r.light, r.vent_lps, r.hours, r.winter, r.summer, r.solar, r.humid]
    )  # fmt: skip


def targets(heat_w: np.ndarray, cool_w: np.ndarray) -> np.ndarray:
    return np.column_stack([np.log1p(heat_w / 100.0), np.log1p(cool_w / 100.0)])


def from_targets(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    w = np.expm1(np.clip(y, 0, 30)) * 100.0
    return w[:, 0], w[:, 1]


@dataclass
class Surrogate:
    version: int
    mean: np.ndarray
    std: np.ndarray
    W1: np.ndarray
    b1: np.ndarray
    W2: np.ndarray
    b2: np.ndarray
    drop: list = field(default_factory=list)      # columns zeroed by the feature pipeline (a defect, when present)
    inv_cov: np.ndarray | None = None              # training distribution of standardised features
    climates: dict = field(default_factory=dict)  # training rows per climate
    defect: str = "none"
    month: int = -1

    def _x(self, X: np.ndarray) -> np.ndarray:
        X = X.copy()
        for c in self.drop:
            X[:, FEATURES.index(c)] = 0.0
        return (X - self.mean) / self.std

    def predict(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        Z = self._x(X)
        h = np.maximum(Z @ self.W1.T + self.b1, 0)
        heat, cool = from_targets(h @ self.W2.T + self.b2)
        cap = MAX_W_PER_M2 * np.exp(X[:, 0])
        return np.minimum(heat, cap), np.minimum(cool, cap)

    def distance(self, X: np.ndarray) -> np.ndarray:
        """Squared Mahalanobis distance of each row from the training distribution."""
        Z = self._x(X)
        return np.einsum("ij,jk,ik->i", Z, self.inv_cov, Z)

    def to_json(self) -> dict:
        arr = {k: np.round(getattr(self, k), 10).tolist() for k in ("mean", "std", "W1", "b1", "W2", "b2", "inv_cov")}
        return {"version": self.version, "drop": self.drop, "climates": self.climates, "defect": self.defect, "month": self.month, **arr}

    @staticmethod
    def from_json(d: dict) -> Surrogate:
        arr = {k: np.array(d[k]) for k in ("mean", "std", "W1", "b1", "W2", "b2", "inv_cov")}
        return Surrogate(d["version"], drop=d["drop"], climates=d["climates"], defect=d["defect"], month=d["month"], **arr)


def train(X: np.ndarray, Y: np.ndarray, climates: list[str], cfg: dict, seed: int, version: int, defect: str = "none", month: int = -1) -> Surrogate:
    """One hidden layer, mean squared error on log loads, Adam. Deterministic for a seed."""
    r = np.random.default_rng(seed)
    drop = list(STALE) if defect == "stale_features" else []
    X = X.copy()
    for c in drop:
        X[:, FEATURES.index(c)] = 0.0
    mean, std = X.mean(axis=0), X.std(axis=0)
    std = np.where(std < 1e-6, 1.0, std)
    Z = (X - mean) / std
    n, d = Z.shape
    h = cfg["hidden"]
    W1 = r.normal(0, np.sqrt(2 / d), (h, d))
    b1 = np.zeros(h)
    W2 = r.normal(0, np.sqrt(1 / h), (2, h))
    b2 = Y.mean(axis=0).copy()
    params = [W1, b1, W2, b2]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    step, lr, batch = 0, cfg["lr"], 256
    for _ in range(cfg["epochs"]):
        order = r.permutation(n)
        for s in range(0, n, batch):
            idx = order[s : s + batch]
            zb, yb = Z[idx], Y[idx]
            hp = zb @ W1.T + b1
            hb = np.maximum(hp, 0)
            g = (hb @ W2.T + b2 - yb) * (2 / len(idx))
            grads = [((g @ W2) * (hp > 0)).T @ zb, ((g @ W2) * (hp > 0)).sum(axis=0), g.T @ hb, g.sum(axis=0)]
            step += 1
            for i, gr in enumerate(grads):
                m[i] = 0.9 * m[i] + 0.1 * gr
                v[i] = 0.999 * v[i] + 0.001 * gr * gr
                params[i] -= lr * (m[i] / (1 - 0.9**step)) / (np.sqrt(v[i] / (1 - 0.999**step)) + 1e-8)
    cov = np.cov(Z.T) + 1e-3 * np.eye(d)
    counts: dict[str, int] = {}
    for c in climates:
        counts[c] = counts.get(c, 0) + 1
    return Surrogate(version, mean, std, *params, drop=drop, inv_cov=np.linalg.inv(cov), climates=counts, defect=defect, month=month)


def sizing_loss(pred_h, pred_c, true_h, true_c, under_weight: float = 3.0, floor_w: float = 200.0) -> float:
    """Asymmetric relative error over heating and cooling: undersizing counts `under_weight` times."""
    out = []
    for p, t in ((pred_h, true_h), (pred_c, true_c)):
        e = (p - t) / np.maximum(t, floor_w)
        out.append(np.where(e < 0, -under_weight * e, e))
    return float(np.mean(np.concatenate(out))) if len(true_h) else 0.0
