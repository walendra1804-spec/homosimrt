from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class MetabolicModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        intensity = clamp(activity.intensity, 0.0, 1.0)

        basal_w = 80.0
        work_w = state.leg_work_w
        state.heat_prod_w = basal_w + 0.8 * work_w

        o2_supply = clamp(250.0 + 80.0 * state.co_l_min, 200.0, 1200.0)
        o2_demand = max(200.0, state.o2_demand_leg_ml_min)
        deficit = clamp((o2_demand - o2_supply) / 400.0, 0.0, 1.0)

        lact_target = 1.0 + 8.0 * deficit + 2.0 * intensity
        state.lactate_mmol_l += (lact_target - state.lactate_mmol_l) * (dt / 60.0)

        insulin_target = 10.0 + 0.06 * (state.glucose_mgdl - 90.0) * self._profile.insulin_sensitivity
        insulin_target = clamp(insulin_target, 2.0, 80.0)
        state.insulin_arb += (insulin_target - state.insulin_arb) * (dt / 120.0)

        glucose_target = self._profile.baseline_glucose_mgdl + 10.0 * deficit + 5.0 * intensity
        uptake = 0.015 * state.insulin_arb * (dt / 60.0)
        state.glucose_mgdl += (glucose_target - state.glucose_mgdl) * (dt / 300.0)
        state.glucose_mgdl -= uptake * (state.glucose_mgdl - 60.0)

