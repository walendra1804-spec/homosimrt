# Model v1 (skeleton)

This v1 model is intentionally simple and tuned for real-time stability, not physiological fidelity.

## What’s “real” in v1

- Coupled feedback structure exists: activity → O2 demand → lactate/chemo → ventilation → CO2/pH → autonomic tone → HR/BP.
- Leg neuropathy affects motor/sensory conduction + reflex gain and increases effort under activity.
- Meals can add a gut carbohydrate reservoir that raises glucose over time; liver glycogen buffers glucose crudely.

## What’s simplified

- Whole-body uses coarse lumped variables with heuristic time constants.
- Electrolytes/renal are slow relaxations (no detailed nephron).
- No explicit multi-compartment blood gas transport; SpO2 is a simple mapping from PaO2.
- GI/liver are placeholders (single reservoir + heuristic absorption/buffering).

## Next upgrades (planned)

- Scenario events applied in-engine (currently UI controls are immediate; events are parsed but not executed yet).
- Replace heuristics with identifiable parameters and reference ranges (targets + regression tests).
- Optional Taichi backend for high-element modules (e.g., peripheral nerve segments, micro-perfusion grid).
