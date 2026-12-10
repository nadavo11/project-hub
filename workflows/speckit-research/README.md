# ProjectHub Research extension for Spec Kit

Namespaced (`speckit.research.*`) scientific workflow that sits next to vanilla Spec Kit without modifying it.
Installed by `python3 workflows/speckit.py init <project>` (or `specify extension add --dev workflows/speckit-research`).

| Variant | Commands | Artifacts (in the feature directory) |
|---|---|---|
| Exploratory | `/speckit-research-explore` | `exploration.md` |
| Confirmatory | `assess → specify → design → review → pilot → run → evaluate → decide` | `assessment.md`, `protocol.md`, `review.md`, `pilot.md`, `results.md`, `decision.md` |

The feature directory is `$SPECIFY_FEATURE_DIRECTORY` when ProjectHub binds one to the chat thread, otherwise a new
`specs/<YYYYMMDD-HHMMSS>-<slug>/`. Commands never write `.specify/feature.json`, so parallel agents stay isolated.
`protocol.md` is the pre-registration: after `review`, its hypothesis and criteria are frozen; later changes are
appended to its *Deviations* table, never edited in place. A negative or inconclusive result is a valid outcome.
See `docs/WORKFLOWS.md`.
