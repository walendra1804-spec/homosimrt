from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class DigestiveModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        # Very coarse GI model:
        # - gut_carbs_g is a reservoir from meals
        # - gut_absorb_g_min is the current absorption rate (smoothed)
        # - absorbed carbs raise blood glucose (handled here as well for simplicity)
        if state.gut_carbs_g <= 0.0 and state.gut_absorb_g_min <= 0.01:
            state.gut_absorb_g_min = 0.0
            return

        target_absorb = clamp(10.0 + 8.0 * clamp(activity.intensity, 0.0, 1.0), 0.0, 25.0)
        if state.gut_carbs_g < 5.0:
            target_absorb *= clamp(state.gut_carbs_g / 5.0, 0.0, 1.0)

        # Faster relaxation so meal effect is visible quickly in the demo GUI.
        state.gut_absorb_g_min += (target_absorb - state.gut_absorb_g_min) * (dt / 10.0)
        state.gut_absorb_g_min = clamp(state.gut_absorb_g_min, 0.0, 20.0)

        absorbed_g = min(state.gut_carbs_g, state.gut_absorb_g_min * (dt / 60.0))
        state.gut_carbs_g -= absorbed_g

        # Map grams absorbed to mg/dL delta (highly simplified):
        # Assume distribution in ECF ~ 14 L -> 140 dL.
        delta_mgdl = (absorbed_g * 1000.0) / 140.0
        state.glucose_mgdl += delta_mgdl
