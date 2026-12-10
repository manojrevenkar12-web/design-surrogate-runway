# ADR 0001: The calculation answers when the model has not seen enough

## Context

A surrogate trained on yesterday's projects extrapolates confidently into a new market (a 46 °C design day) or a new
building type (a lab's ventilation) and undersizes plant. Gates cannot fix this: there is no physics-checked data for
a slice nobody has calculated yet.

## Decision

Every room is scored for distance from the training distribution (squared Mahalanobis distance on standardised
features) and its climate's training count. Rooms beyond `fallback.chi2`, or in a climate with fewer than
`fallback.min_climate_rows` training rooms, go to the engineering calculation. Their results become training data.

## Consequences

- Undersized plants fall from about 35 to about 3 a year in the study; the surrogate answers about half the rooms.
- The fallback share is a product metric: it says how much of the work the surrogate can carry.
