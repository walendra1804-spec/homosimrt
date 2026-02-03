from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class LiverModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        # Very coarse liver glycogen buffering:
        # - When glucose is high, store some into glycogen.
        # - When glucose is low, release from glycogen.
        glucose = state.glucose_mgdl

        store = 0.0
        release = 0.0
        if glucose > 110.0:
            store = clamp((glucose - 110.0) * 0.02, 0.0, 1.5)  # g/min
        elif glucose < 80.0:
            release = clamp((80.0 - glucose) * 0.03, 0.0, 2.0)  # g/min

        dt_min = dt / 60.0
        store_g = min(state.liver_glycogen_g, store * dt_min)  # capped by available space later
        release_g = min(state.liver_glycogen_g, release * dt_min)

        max_gly = 160.0
        space = max(0.0, max_gly - state.liver_glycogen_g)
        store_g = min(space, store_g)

        state.liver_glycogen_g += store_g
        state.liver_glycogen_g -= release_g
        state.liver_glycogen_g = clamp(state.liver_glycogen_g, 0.0, max_gly)

        # Convert released glycogen to blood glucose (mg/dL) using same rough ECF assumption.
        delta_mgdl = (release_g * 1000.0) / 140.0
        state.glucose_mgdl += delta_mgdl

