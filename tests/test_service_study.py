"""The service, and the study's discipline."""

import copy
import json

import pytest
from fastapi.testclient import TestClient

from dsr import cli
from dsr.study.claims import evaluate
from dsr.study.reproduce import check


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import os

    os.environ["DSR_REGISTRY"] = str(tmp_path_factory.mktemp("reg"))
    from dsr.serve import app as appmod

    return TestClient(appmod.app)


def example(name):
    return json.loads((cli.ROOT / f"deploy/examples/{name}.json").read_text())


def test_ready_and_sizes_a_home_market_office_with_the_surrogate(client):
    assert client.get("/readyz").json()["model"] == 1
    r = client.post("/v1/size", json=example("zurich-office"), headers={"x-trace-id": "abc"})
    assert r.status_code == 200 and r.headers["x-trace-id"] == "abc"
    body = r.json()
    assert body["out_of_distribution_rooms"] == 0
    assert body["building"]["cooling_unit_kw"] >= body["building"]["cool_kw"] * 1.1 - 1e-6


def test_a_market_the_model_has_not_seen_goes_to_the_calculation(client):
    body = client.post("/v1/size", json=example("dubai-lab")).json()
    assert body["out_of_distribution_rooms"] == len(body["rooms"])
    assert {r["route"] for r in body["rooms"]} <= {"calculation_ood", "calculation_decision_check"}


def test_bad_input_and_ungated_promotion_are_refused(client):
    bad = example("zurich-office")
    bad["climate"] = "atlantis"
    assert client.post("/v1/size", json=bad).status_code == 422
    model = json.loads((cli.ROOT / "deploy/model/v1.json").read_text())
    model["version"] = 7
    assert client.post("/v1/models", json={"model": model, "fingerprint": {"data": "x"}}).json()["version"] == 7
    assert client.post("/v1/models/7/promote", json={"to": "shadow", "actor": "ci"}).status_code == 409
    assert "dsr_promotions_refused_total 1.0" in client.get("/metrics").text


def test_claims_need_every_check():
    r = {"a": {"x": 1.0, "y": 2.0}}
    claims = [
        {"id": "both", "text": "", "checks": [{"path": "a.x", "op": "<", "ref": "a.y"}, {"path": "a.y", "op": ">=", "value": 3}]},
        {"id": "one", "text": "", "checks": [{"path": "a.x", "op": "<=", "ref": "a.y", "factor": 0.5}]},
    ]
    assert [e["holds"] for e in evaluate(r, claims)] == [False, True]


def test_reproduction_keeps_verdicts_strict():
    committed = json.loads((cli.RES / "dev.json").read_text())
    claims, tol = cli.load("claims")["claims"], cli.load("platform")["reproduction"]["retrained"]
    assert check(committed, copy.deepcopy(committed), claims, tol)["identical"]
    moved = copy.deepcopy(committed)
    moved["designs"]["platform"]["engineer_hours"] *= 1.02
    assert check(committed, moved, claims, tol)["ok"]
    flipped = copy.deepcopy(committed)
    flipped["derived"]["hours_saved_share"] = 0.2
    assert not check(committed, flipped, claims, tol)["ok"]


def test_heldout_refuses_without_a_matching_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RES", tmp_path)
    assert cli.main(["heldout"]) == 1
    (tmp_path / "heldout.json").write_text("{}")
    assert cli.main(["lock"]) == 1
