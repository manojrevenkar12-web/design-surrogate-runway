# design-surrogate-runway

**MLOps for engineering-design AI: the platform that lets surrogate models size building heating and cooling plants
in production without undersizing them.** A surrogate turns a room's geometry, fabric, use and climate into its peak
loads in milliseconds instead of an engineer's calculation. Trained on yesterday's projects, it is excellent where it
has seen enough and confidently wrong where it has not: a new market, a new building type, a broken feature join. An
undersized plant is a redesign; an oversized one is money and embodied carbon nobody needed. This repository is the
machinery that decides when the surrogate may answer, and the evidence of what that is worth.

- **Physics checks per climate and building type.** A candidate is compared with production on every slice that has
  enough physics-checked rooms, with undersizing weighted three times; one slice getting worse stops the release
  ([src/dsr/sim/run.py](src/dsr/sim/run.py), [src/dsr/model.py](src/dsr/model.py)).
- **A month in shadow** on live projects' audited rooms before promotion, and **rollback** when live audits show the
  production model undersizing ([src/dsr/registry.py](src/dsr/registry.py)).
- **Fallback to the engineering calculation** for rooms outside the training distribution (Mahalanobis distance, or a
  climate the model has barely seen); those rooms become training data, so coverage grows.
- **A decision check:** where the surrogate's uncertainty could change the plant unit chosen from the catalogue, the
  building is calculated by hand. Effort goes where it changes the decision.
- **A service** (FastAPI) that sizes a project, routes every room, exposes Prometheus metrics and trace IDs, and runs
  the registry's promotions; a **Helm chart** and **Terraform for Azure** (AKS with a GPU training pool that scales to
  zero, ACR, Key Vault, Log Analytics with managed Prometheus) in [deploy/](deploy/) and [infra/](infra/).
- **The engineering calculation** in [src/dsr/world/physics.py](src/dsr/world/physics.py): steady-state heating,
  an hourly two-day cooling simulation with solar gains by orientation, schedules, latent loads and thermal mass, and
  a coincident building peak. It is the truth the surrogates learn and are judged against.

![Undersized plants](docs/charts/undersized.svg)

## Is it worth it? Six ways to run the same years

{{designs}}

Every design meets the same {{projects}} projects and {{rooms}} rooms a year, in {{markets}}; new markets and building
types (hospitals, labs) open during the year, and a tenth of the model team's monthly candidates carry a defect
(a broken feature join, a unit bug, a sampling bug). Engineers audit 5% of rooms in every design.

### Results ({{split}}: {{years}} simulated years, mean per year, seed {{seed}})

| Design | Undersized plants | Oversized kW | Embodied tCO₂ | Engineer hours | Rooms by surrogate | Promotions | Regressions shipped | Stopped at gate | Stopped in shadow | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
{{table}}

What the numbers say:

- **Shipping on the average is a disaster.** It undersizes {{u_a}} plants a year and costs {{c_a}}; the platform
  undersizes {{u_l}} and costs {{c_l}}: {{gain_a}} a year less.
- **Fallback does most of the work.** Without it, {{u_nf}} undersized plants a year. Knowing when not to answer is
  worth more than any gate.
- **The decision check is cheap insurance.** Without it {{u_ndc}} undersized plants a year; with it {{u_l}}, and lower
  cost overall.
- **Sliced gates ship fewer regressions** ({{reg_l}} against {{reg_ns}} a year on the average gate), but not none.
- **Engineers get {{h_saved}} of their calculation hours back** ({{h_saved_abs}} hours a year); the surrogate answers
  {{surr}} of rooms.
- **Not yet cheaper than engineers.** At {{hours_room}} engineering hours per room, calculating every room costs
  {{c_p}} and undersizes {{u_p}} plants a year; the platform costs {{vs_phys}} more. It breaks even at
  **{{break_even}} hours per room**. Both are stated as limits in the claims.

![Engineer hours](docs/charts/hours.svg)
![Cost](docs/charts/cost.svg)

### The platform against each other design, year by year

| Against | Cost saved a year | Years cheaper | Years with no more undersized plants |
|---|---|---|---|
{{cmp_table}}

### Pre-registered claims ({{held}} hold on the {{split}} years)

Written after the dev years, locked by hash (`results/heldout.lock`) before the held-out years ran once
([configs/claims.yml](configs/claims.yml), [docs/HELDOUT_LOG.md](docs/HELDOUT_LOG.md)).

{{claims}}

## Limits

- **The world is simulated.** Projects, rooms, markets, the model team's defects and all costs are assumptions in
  [configs/](configs/). The surrogates are trained for real (numpy) and judged against the engineering calculation.
- **The calculation is simplified.** Steady-state heating and a two-day hourly cooling model, not a full dynamic
  simulation; plants are sized with the firm's diversity rule for every design, including the engineers'.
- **The registry is a file store with MLflow's stages.** On Azure it sits on an MLflow-compatible Azure ML registry
  behind the same interface; that adapter is not included.
- **Terraform and Helm are validated in CI, not applied:** there is no Azure subscription behind this repository.
- **Bit for bit on one machine, not across CPUs.** Training follows a different rounding path on another CPU, so CI
  reruns the dev years and requires the same claim verdicts and the headline numbers within tolerance.

## Run it

```bash
pip install -e ".[dev]" -c constraints.txt
pytest -q
dsr dev && dsr claims           # {{years}} years per split, about {{seconds}} s
dsr readme && dsr export

uvicorn dsr.serve.app:app --port 8000
curl -s localhost:8000/v1/size -H 'content-type: application/json' -d @deploy/examples/zurich-office.json
```

Docker: `docker build -t dsr . && docker run -p 8080:8080 dsr`. Dashboard: `cd dashboard && npm ci && npm run dev`.

![Dashboard](docs/screens/overview.png)

## Layout

```
src/dsr/world      the engineering calculation, projects, markets and building types
src/dsr/model.py   the surrogate, its feature contract, OOD distance and the asymmetric sizing loss
src/dsr/sim        a year under each design: serving, audits, candidates, gates, shadow, rollback
src/dsr/registry.py  candidate -> shadow -> production, with the evidence each step needs
src/dsr/serve      the FastAPI sizing service with Prometheus metrics
infra/terraform    AKS (system + GPU training pool), ACR, Key Vault, Log Analytics, managed Prometheus
deploy/helm/dsr    deployment, HPA, PDB, probes, ServiceMonitor
dashboard/         React + motion dashboard over results/
```

README.md is generated from [docs/README.template.md](docs/README.template.md) by `dsr readme`.
