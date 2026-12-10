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

- **Engineers calculate every room**: Today's practice: the engineering calculation for every room, reviewed by an engineer. Accurate and slow.
- **Surrogate, shipped on its average error**: A new model goes live when its error on a random holdout of past projects improves. No slices, no shadow, no fallback, no monitoring.
- **Platform without fallback**: Everything but routing out-of-distribution rooms to the engineering calculation.
- **Platform, gated on the average only**: Shadow, fallback and rollback, but the release gate looks at the average error, not each climate and building type.
- **Platform without the decision check**: Everything but calculating the building by hand when the surrogate's uncertainty could change the plant unit chosen.
- **Platform: sliced gates, shadow, fallback, rollback**: Physics checks per climate and building type, a month in shadow on live projects, out-of-distribution rooms routed to the engineering calculation, a hand calculation where the surrogate's uncertainty could change the plant chosen, bias correction per slice from audits, and rollback when live audits show undersizing.

Every design meets the same 168 projects and 14,322 rooms a year, in oslo, zurich, london, toronto, madrid, dubai, singapore; new markets and building
types (hospitals, labs) open during the year, and a tenth of the model team's monthly candidates carry a defect
(a broken feature join, a unit bug, a sampling bug). Engineers audit 5% of rooms in every design.

### Results (held-out: 6 simulated years, mean per year, seed 59)

| Design | Undersized plants | Oversized kW | Embodied tCO₂ | Engineer hours | Rooms by surrogate | Promotions | Regressions shipped | Stopped at gate | Stopped in shadow | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| Engineers calculate every room | 0.7 | 3,104 | 621 | 7,161 | 0% | 0.0 | 0.0 | 0.0 | 0.0 | €1.99m |
| Surrogate, shipped on its average error | 37.2 | 22,962 | 4,592 | 791 | 100% | 5.2 | 4.0 | 6.8 | 0.0 | €10.40m |
| Platform without fallback | 28.0 | 15,150 | 3,030 | 2,726 | 70% | 4.3 | 3.5 | 4.7 | 2.5 | €7.46m |
| Platform, gated on the average only | 2.2 | 3,621 | 724 | 4,108 | 48% | 6.8 | 5.2 | 3.8 | 0.8 | €2.04m |
| Platform without the decision check | 3.0 | 4,371 | 874 | 2,846 | 68% | 4.5 | 3.3 | 5.2 | 2.2 | €2.20m |
| **Platform: sliced gates, shadow, fallback, rollback** | 1.3 | 3,708 | 742 | 4,154 | 47% | 4.8 | 4.2 | 4.8 | 1.8 | €2.03m |

What the numbers say:

- **Shipping on the average is a disaster.** It undersizes 37.2 plants a year and costs €10.40m; the platform
  undersizes 1.3 and costs €2.03m: €8.38m a year less.
- **Fallback does most of the work.** Without it, 28.0 undersized plants a year. Knowing when not to answer is
  worth more than any gate.
- **The decision check is cheap insurance.** Without it 3.0 undersized plants a year; with it 1.3, and lower
  cost overall.
- **Sliced gates ship fewer regressions** (4.2 against 5.2 a year on the average gate), but not none.
- **Engineers get 42% of their calculation hours back** (3,007 hours a year); the surrogate answers
  47% of rooms.
- **Not yet cheaper than engineers.** At 0.5 engineering hours per room, calculating every room costs
  €1.99m and undersizes 0.7 plants a year; the platform costs €41k more. It breaks even at
  **0.55 hours per room**. Both are stated as limits in the claims.

![Engineer hours](docs/charts/hours.svg)
![Cost](docs/charts/cost.svg)

### The platform against each other design, year by year

| Against | Cost saved a year | Years cheaper | Years with no more undersized plants |
|---|---|---|---|
| Engineers calculate every room | −€41k | 3 of 6 | 3 of 6 |
| Surrogate, shipped on its average error | €8.38m | 6 of 6 | 6 of 6 |
| Platform without fallback | €5.43m | 6 of 6 | 6 of 6 |
| Platform, gated on the average only | €14k | 2 of 6 | 6 of 6 |
| Platform without the decision check | €175k | 4 of 6 | 5 of 6 |

### Pre-registered claims (8 of 8 hold on the held-out years)

Written after the dev years, locked by hash (`results/heldout.lock`) before the held-out years ran once
([configs/claims.yml](configs/claims.yml), [docs/HELDOUT_LOG.md](docs/HELDOUT_LOG.md)).

- ✅ **platform_beats_shipping_on_the_average**: Against shipping surrogates on their average error, the platform undersizes at most a fifth as many plants, costs at least EUR 5m a year less, and is cheaper in at least 5 of 6 years.
- ✅ **fallback_is_what_keeps_plants_sized**: Routing out-of-distribution rooms to the engineering calculation cuts undersized plants to at most a quarter, and is cheaper in at least 5 of 6 years.
- ✅ **decision_check_pays_for_itself**: Calculating the building by hand when the surrogate's uncertainty could change the unit chosen cuts undersized plants by at least a quarter and costs less overall.
- ✅ **sliced_gates_ship_fewer_regressions**: Gating each climate and building type against physics ships fewer regressions than gating on the average, and undersizes no more plants in at least 4 of 6 years.
- ✅ **engineers_get_time_back**: The platform saves at least 30% of the engineering hours spent on load calculations.
- ✅ **limit_not_yet_cheaper_than_engineers**: Stated limit: at 0.5 engineering hours per room the platform still costs more than calculating every room by hand; it breaks even below 1 hour per room.
- ✅ **limit_engineers_undersize_less**: Stated limit: calculating every room still undersizes fewer plants than the platform does.
- ✅ **limit_regressions_still_ship**: Stated limit: even with sliced gates and shadow, at least one regression a year reaches production on average.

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
dsr dev && dsr claims           # 6 years per split, about 92.2 s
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
