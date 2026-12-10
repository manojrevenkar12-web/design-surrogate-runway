# SKILLS.md

## Open a new market or building type

1. Add it to `configs/world.yml` with the month it opens.
2. Expect the fallback share to jump: its rooms are out of distribution until enough are calculated.
3. Run `dsr dev`; check the slice appears in the gates once it has `min_slice_rows` golden or holdout rooms.

## Release a surrogate by hand (service)

1. `POST /v1/models` with the model JSON and its fingerprint (data, code, config).
2. `POST /v1/models/{v}/evidence` with `sliced_gate` (`passed`, failed slices), then promote to `shadow`.
3. After a month alongside production, record `shadow_report` and promote to `production`.
4. `POST /v1/rollback` if live audits show undersizing; the previous version returns.

## Change a gate, a threshold or a cost

1. Change `configs/platform.yml`; never a number in code.
2. `dsr dev && dsr claims`. If the held-out years have run, the claims stand as they are: write new claims for the
   next held-out split, never edit the locked ones.

## Run the held-out years

1. `dsr claims` holds on dev; `dsr lock`.
2. `dsr heldout` once. Record the outcome, failures included, in `docs/HELDOUT_LOG.md`.
3. `dsr readme && dsr export`; commit results, README, charts and dashboard data together.
