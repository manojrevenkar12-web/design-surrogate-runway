# AGENTS.md

How to work in this repository. Read this before changing anything.

## Fast feedback

```bash
pip install -e ".[dev]" -c constraints.txt && pytest -q     # about 2 s
dsr dev && dsr claims                                        # the dev study, about 90 s
uvicorn dsr.serve.app:app --port 8000                        # the sizing service
cd dashboard && npm ci && npm test
```

## Invariants

1. **The engineering calculation is the truth.** Surrogates are judged against `src/dsr/world/physics.py`, never
   against each other. A change to the calculation is a change to the world and needs an ADR.
2. **A release needs evidence.** The registry refuses a promotion without the gate's evidence (fingerprint, sliced
   physics gate, shadow report). No code path writes a production model around it.
3. **Undersizing costs more than oversizing.** The sizing loss weights undersizing three times; never replace it with a
   symmetric metric in a gate.
4. **Out of distribution means the calculation answers.** The service and the study route the same rooms the same
   way (`in_dist` in the study, the same rule in `serve/app.py`).
5. **Same luck for every design.** Every random draw in the world is keyed (`src/dsr/lib/keyed.py`) by what it is
   about; a design never changes which projects arrive or which candidates carry defects.
6. **Settings live in `configs/`; reports are generated.** No magic numbers in code; never edit `README.md`,
   `docs/charts/` or `dashboard/public/data/` by hand.
7. **Held-out once.** `configs/claims.yml` is not edited after `dsr lock`; a failed claim is reported in
   `docs/HELDOUT_LOG.md`, not rewritten.

## Conventions

- Python 3.11+; numpy and PyYAML in the core, FastAPI and prometheus-client in the service; ruff for lint.
- Infrastructure changes go through `terraform fmt` and `terraform validate`; the Helm chart through `helm lint`.
- A new design is a block in `configs/platform.yml`, never a branch in the study code.
