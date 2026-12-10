"""Write the dashboard's data file."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from dsr.report.readme import LEAD, ORDER, SHORT


def export(root: Path) -> None:
    res = root / "results"
    split = "heldout" if (res / "heldout.json").exists() else "dev"
    r = json.loads((res / f"{split}.json").read_text())
    cl = json.loads((res / f"claims-{split}.json").read_text()) if (res / f"claims-{split}.json").exists() else None
    platform = yaml.safe_load((root / "configs/platform.yml").read_text())
    world = yaml.safe_load((root / "configs/world.yml").read_text())
    data = {
        "split": split,
        "order": ORDER,
        "short": SHORT,
        "labels": {k: platform["designs"][k]["label"] for k in ORDER},
        "notes": {k: platform["designs"][k]["note"] for k in ORDER},
        "lead": LEAD,
        "results": r,
        "claims": cl,
        "markets": {k: {"opens": v["opens"], "summer": v["summer"], "winter": v["winter"]} for k, v in world["climates"].items()},
        "costs": platform["costs"],
    }
    out = root / "dashboard/public/data/results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False))
