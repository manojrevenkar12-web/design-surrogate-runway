# ADR 0003: Calculate by hand where the error could change the decision

## Context

Engineers do not buy room loads; they buy a plant from a catalogue. A 3% error changes nothing when the need sits in
the middle of a catalogue step and everything when it sits on a boundary.

## Decision

When need x (1 - band) and need x (1 + band) select different catalogue units, the building is calculated by hand.

## Consequences

- Undersized plants fall by about half against the platform without the check, and the total cost falls too.
- Engineering hours rise where they change the outcome, not uniformly.
