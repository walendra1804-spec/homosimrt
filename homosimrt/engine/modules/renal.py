from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class RenalModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        map_target = float(self._profile.baseline_map_mmhg)
        perf = clamp((state.map_mmhg - 40.0) / 60.0, 0.0, 1.2)

        urine_target = 1.0 * perf
        urine_target *= clamp(state.v_plasma_l / 3.0, 0.2, 1.5)
        urine_target *= clamp(1.0 - 0.25 * clamp(activity.intensity, 0.0, 1.0), 0.5, 1.0)
        state.urine_ml_min += (urine_target - state.urine_ml_min) * (dt / 180.0)
        state.urine_ml_min = clamp(state.urine_ml_min, 0.0, 15.0)

        v_target = 3.0 + 0.004 * (state.map_mmhg - map_target)
        v_target = clamp(v_target, 2.0, 4.0)
        state.v_plasma_l += (v_target - state.v_plasma_l) * (dt / 3600.0)

        state.na_plasma_mmol_l += (140.0 - state.na_plasma_mmol_l) * (dt / 7200.0)
        state.k_plasma_mmol_l += (4.0 - state.k_plasma_mmol_l) * (dt / 7200.0)
        state.osm_plasma_mosm_kg = 2.0 * state.na_plasma_mmol_l + state.glucose_mgdl / 18.0

