"""The engineering calculation, the surrogate and the registry."""

import copy

import numpy as np
import pytest
import yaml

from dsr.cli import ROOT
from dsr.model import FEATURES, STALE, Surrogate, features, sizing_loss, targets, train
from dsr.registry import GateRefused, Registry
from dsr.world.physics import heating_peak, room_loads, select
from dsr.world.projects import history, make_project, month_projects

WORLD = yaml.safe_load((ROOT / "configs/world.yml").read_text())


@pytest.fixture(scope="module")
def project():
    return make_project(WORLD, np.random.default_rng(1), "t", 0, "zurich", "office")


def test_heating_grows_with_the_temperature_difference(project):
    cold = copy.deepcopy(project.rooms)
    cold.winter = cold.winter - 10
    assert (heating_peak(cold, 21) > heating_peak(project.rooms, 21)).all()


def test_coincident_cooling_peak_is_below_the_sum_of_room_peaks(project):
    heat, cool, profile = room_loads(project.rooms, WORLD["internal_temp"])
    assert (cool >= 0).all() and (heat > 0).all()
    assert profile.sum(axis=1).max() <= cool.sum() + 1e-6
    assert project.cool_need_kw == pytest.approx(profile.sum(axis=1).max() / 1000)


def test_catalogue_selection_covers_need_and_margin():
    cat = WORLD["plant"]["catalogue_kw"]
    got = select(cat, np.array([90.0, 3000.0, 7000.0]), 0.1)
    assert got[0] == 100
    assert got[1] >= 3300 and got[2] >= 7700


def test_world_is_keyed():
    a = month_projects(WORLD, "dev", 0, 5)
    b = month_projects(WORLD, "dev", 0, 5)
    assert [p.pid for p in a] == [p.pid for p in b] and np.array_equal(a[3].cool_w, b[3].cool_w)


@pytest.fixture(scope="module")
def trained():
    hist = history(WORLD, "dev", 0)[:40]
    X = np.concatenate([features(p.rooms) for p in hist])
    Y = np.concatenate([targets(p.heat_w, p.cool_w) for p in hist])
    th = np.concatenate([p.heat_w for p in hist])
    tc = np.concatenate([p.cool_w for p in hist])
    clim = [p.climate for p in hist for _ in range(len(p.heat_w))]
    return X, Y, th, tc, clim


def test_surrogate_learns_the_calculation(trained):
    X, Y, th, tc, clim = trained
    m = train(X, Y, clim, {"hidden": 32, "epochs": 30, "lr": 0.003}, 1, 1)
    ph, pc = m.predict(X)
    assert sizing_loss(ph, pc, th, tc) < 0.25
    assert abs(ph.sum() / th.sum() - 1) < 0.05 and abs(pc.sum() / tc.sum() - 1) < 0.05


def test_out_of_distribution_rooms_are_far(trained):
    X, Y, th, tc, clim = trained
    m = train(X, Y, clim, {"hidden": 16, "epochs": 3, "lr": 0.003}, 1, 1)
    lab = make_project(WORLD, np.random.default_rng(2), "d", 9, "dubai", "lab")
    assert np.median(m.distance(features(lab.rooms))) > 10 * np.median(m.distance(X))
    assert m.climates.get("dubai", 0) == 0


def test_stale_feature_defect_reaches_serving_and_the_model_roundtrips(trained):
    X, Y, th, tc, clim = trained
    m = train(X, Y, clim, {"hidden": 16, "epochs": 2, "lr": 0.003}, 1, 2, defect="stale_features")
    assert m.drop == STALE
    X2 = X.copy()
    X2[:, FEATURES.index("ach")] *= 5
    assert np.allclose(m.predict(X)[0], m.predict(X2)[0])
    m2 = Surrogate.from_json(m.to_json())
    assert np.allclose(m2.predict(X)[1], m.predict(X)[1], rtol=1e-8)


def test_loss_punishes_undersizing():
    t = np.array([1000.0])
    assert sizing_loss(t * 0.9, t, t, t) > sizing_loss(t * 1.1, t, t, t)


def test_registry_gates_promotion_and_rollback(tmp_path, trained):
    X, Y, th, tc, clim = trained
    reg = Registry(tmp_path)
    base = train(X, Y, clim, {"hidden": 8, "epochs": 1, "lr": 0.003}, 1, 1)
    reg.bootstrap(base, "seed")
    cand = train(X, Y, clim, {"hidden": 8, "epochs": 1, "lr": 0.003}, 2, 2)
    reg.register(cand, {"data": "d1"})
    with pytest.raises(GateRefused):
        reg.promote(2, "shadow", "ci")
    reg.record(2, "fingerprint", {"data": "d1"})
    reg.record(2, "sliced_gate", {"passed": False, "failed": ["dubai/lab"]})
    with pytest.raises(GateRefused):
        reg.promote(2, "shadow", "ci")
    reg.record(2, "sliced_gate", {"passed": True})
    reg.promote(2, "shadow", "ci")
    reg.record(2, "shadow_report", {"passed": True})
    reg.promote(2, "production", "ci")
    assert reg.production().version == 2
    assert reg.rollback("ci") == 1 and reg.index["versions"]["2"]["stage"] == "rolled_back"
