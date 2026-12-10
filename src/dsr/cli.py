"""
dsr: run the study.

  dsr dev          every design over the dev years
  dsr claims       evaluate the pre-registered claims (configs/claims.yml) on the dev results
  dsr lock         freeze the claims and the dev results before the held-out years
  dsr heldout      every design over the held-out years, exactly once
  dsr readme       generate README.md and docs/charts from the results
  dsr export       write the dashboard's data file
  dsr seed-model   train the bootstrap production model on hand-calculated history (deploy/model/v1.json)
  dsr reproduce    compare a fresh dev run with a committed one
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"


def load(name: str) -> dict:
    return yaml.safe_load((ROOT / f"configs/{name}.yml").read_text())


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _run(split: str) -> dict:
    from dsr.study.run import run_split

    return run_split(load("world"), load("platform"), split)


def cmd_dev(_a) -> int:
    r = _run("dev")
    _write(RES / "dev.json", r)
    print(f"dev: {r['years']} simulated years, {r['projects']:.0f} projects and {r['rooms']:.0f} rooms a year, {len(r['designs'])} designs, {r['seconds']} s")
    return 0


def _report(split: str) -> int:
    from dsr.study.claims import evaluate

    r = json.loads((RES / f"{split}.json").read_text())
    ev = evaluate(r, load("claims")["claims"])
    _write(RES / f"claims-{split}.json", {"split": split, "held": sum(e["holds"] for e in ev), "total": len(ev), "claims": ev})
    for e in ev:
        print(("HOLDS " if e["holds"] else "FAILS ") + e["id"] + "  " + "; ".join(f"{c['lhs']} {c['op']} {c['rhs']}" for c in e["checks"]))
    print(f"{sum(e['holds'] for e in ev)}/{len(ev)} claims hold on {split}")
    return 0 if all(e["holds"] for e in ev) else 1


def cmd_claims(_a) -> int:
    return _report("dev")


def _lock_record() -> dict:
    return {"claims": _sha(ROOT / "configs/claims.yml"), "dev": _sha(RES / "dev.json")}


def cmd_lock(_a) -> int:
    if (RES / "heldout.json").exists():
        print("held-out results exist already; the lock cannot move")
        return 1
    if _report("dev"):
        print("refusing to lock: not every claim holds on dev")
        return 1
    _write(RES / "heldout.lock", _lock_record())
    print("locked:", _lock_record())
    return 0


def cmd_heldout(_a) -> int:
    lock = RES / "heldout.lock"
    if not lock.exists():
        print("run `dsr lock` first")
        return 1
    if (RES / "heldout.json").exists():
        print("the held-out years have been run once already; that run stands")
        return 1
    if json.loads(lock.read_text()) != _lock_record():
        print("claims or dev results changed after the lock")
        return 1
    r = _run("heldout")
    _write(RES / "heldout.json", r)
    print(f"held-out: {r['years']} years, {r['seconds']} s")
    _report("heldout")
    return 0


def cmd_readme(_a) -> int:
    from dsr.report.readme import render

    render(ROOT)
    print("README.md and docs/charts regenerated")
    return 0


def cmd_export(_a) -> int:
    from dsr.report.export import export

    export(ROOT)
    print("dashboard/public/data/results.json written")
    return 0


def cmd_seed_model(_a) -> int:
    import numpy as np

    from dsr.lib.keyed import tag
    from dsr.model import features, targets, train
    from dsr.world.projects import history

    w = load("world")
    hist = history(w, "dev", 0)
    X = np.concatenate([features(p.rooms) for p in hist])
    Y = np.concatenate([targets(p.heat_w, p.cool_w) for p in hist])
    clim = [p.climate for p in hist for _ in range(len(p.heat_w))]
    m = train(X, Y, clim, {**w["candidates"], "hidden": w["candidates"]["hidden"][0]}, tag("seed-model") % 2**32, 1)
    _write(ROOT / "deploy/model/v1.json", m.to_json())
    print(f"deploy/model/v1.json: trained on {len(X)} hand-calculated rooms")
    return 0


def cmd_reproduce(a) -> int:
    from dsr.study.reproduce import check

    committed = json.loads(Path(a.committed).read_text())
    rerun = json.loads((RES / "dev.json").read_text())
    r = check(committed, rerun, load("claims")["claims"], load("platform")["reproduction"]["retrained"])
    if r["identical"]:
        print("dev study reproduced bit for bit")
    else:
        print(f"dev study reproduced within tolerance: largest relative gap {r['worst_rel']} ({r['worst_key']})")
    for p in r["problems"]:
        print("DIFFERS " + p)
    return 0 if r["ok"] else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="dsr", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    cmds = {
        "dev": cmd_dev,
        "claims": cmd_claims,
        "lock": cmd_lock,
        "heldout": cmd_heldout,
        "readme": cmd_readme,
        "export": cmd_export,
        "seed-model": cmd_seed_model,
        "reproduce": cmd_reproduce,
    }
    for name in cmds:
        sp = sub.add_parser(name)
        if name == "reproduce":
            sp.add_argument("committed", help="a committed dev.json to compare the fresh results/dev.json with")
    a = p.parse_args(argv)
    return cmds[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
