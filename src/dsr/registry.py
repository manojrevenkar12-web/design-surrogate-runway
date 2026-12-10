"""
The model registry: candidate -> shadow -> production -> archived, with the evidence each step needs.

Stages follow MLflow's model registry; the store is a directory of JSON files so it runs anywhere and in tests. On
Azure the same interface sits on an Azure ML (MLflow-compatible) registry; nothing above this module changes.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from dsr.model import Surrogate

GATES = {
    "shadow": ["fingerprint", "sliced_gate"],          # every climate x building type checked against physics
    "production": ["shadow_report"],                   # a month alongside production on live audited rooms
}


class GateRefused(Exception):
    pass


class Registry:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        self.index = json.loads(self.index_path.read_text()) if self.index_path.exists() else {"versions": {}, "production": None, "history": []}

    def _save(self) -> None:
        self.index_path.write_text(json.dumps(self.index, indent=1, sort_keys=True))

    def register(self, model: Surrogate, fingerprint: dict) -> int:
        v = model.version
        (self.root / f"v{v}.json").write_text(json.dumps(model.to_json()))
        self.index["versions"][str(v)] = {"stage": "candidate", "evidence": {"fingerprint": fingerprint}, "registered": time.time()}
        self._save()
        return v

    def record(self, version: int, kind: str, value) -> None:
        self.index["versions"][str(version)]["evidence"][kind] = value
        self._save()

    def promote(self, version: int, to: str, actor: str) -> dict:
        entry = self.index["versions"][str(version)]
        missing = [g for g in GATES.get(to, []) if not entry["evidence"].get(g)]
        failed = [g for g in GATES.get(to, []) if isinstance(entry["evidence"].get(g), dict) and entry["evidence"][g].get("passed") is False]
        if missing or failed:
            raise GateRefused(f"v{version} cannot move to {to}: missing {missing}, failed {failed}")
        if to == "production":
            prev = self.index["production"]
            if prev is not None:
                self.index["versions"][str(prev)]["stage"] = "archived"
                self.index["history"].append(prev)
            self.index["production"] = version
        entry["stage"] = to
        entry.setdefault("log", []).append({"to": to, "actor": actor, "at": time.time()})
        self._save()
        return entry

    def rollback(self, actor: str) -> int | None:
        if not self.index["history"]:
            return None
        bad, prev = self.index["production"], self.index["history"].pop()
        self.index["versions"][str(bad)]["stage"] = "rolled_back"
        self.index["versions"][str(prev)]["stage"] = "production"
        self.index["versions"][str(prev)].setdefault("log", []).append({"to": "production", "actor": actor, "rollback_from": bad, "at": time.time()})
        self.index["production"] = prev
        self._save()
        return prev

    def load(self, version: int) -> Surrogate:
        return Surrogate.from_json(json.loads((self.root / f"v{version}.json").read_text()))

    def production(self) -> Surrogate | None:
        v = self.index["production"]
        return None if v is None else self.load(v)

    def bootstrap(self, model: Surrogate, note: str) -> int:
        """The first production model of an empty registry (the one trained on hand-calculated history)."""
        if self.index["production"] is not None:
            return self.index["production"]
        v = self.register(model, {"note": note})
        self.index["versions"][str(v)]["stage"] = "production"
        self.index["production"] = v
        self._save()
        return v
