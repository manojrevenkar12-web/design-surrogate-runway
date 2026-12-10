# ADR 0002: Gate every climate and building type against physics, then shadow

## Context

A candidate that improves the average can get worse on a slice: a feature join that drops ventilation hurts hospitals
and labs and barely moves the mean. A random holdout follows past work, not the projects arriving now.

## Decision

A candidate must not be worse than production by more than `gates.slice_tolerance` on any slice with at least
`gates.min_slice_rows` physics-checked rooms (golden audits and holdout), with undersizing weighted three times, and no
worse on the recent average beyond training noise. Then it runs a month in shadow on live audited rooms before
promotion. Production is rolled back when live audits show its loss above `monitor.rollback_loss`.

## Consequences

- Fewer regressions reach production than with an average gate, but not none (a stated limit).
- A release takes a month longer.
