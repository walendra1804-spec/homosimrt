from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class ThermalModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        ambient = state.ambient_temp_c
        intensity = clamp(activity.intensity, 0.0, 1.0)

        sweat_target = clamp(0.0 + 8.0 * max(0.0, state.t_core_c - 37.1) + 6.0 * intensity, 0.0, 35.0)
        state.sweat_g_min += (sweat_target - state.sweat_g_min) * (dt / 60.0)

        skin_flow_target = clamp(0.25 + 0.5 * max(0.0, state.t_core_c - 37.0) - 0.15 * state.symp_tone, 0.05, 1.0)
        state.skin_bloodflow_arb += (skin_flow_target - state.skin_bloodflow_arb) * (dt / 60.0)

        loss_w = 6.0 * (state.t_skin_leg_c - ambient) + 0.25 * state.sweat_g_min
        c_core = 3500.0  # J/°C (very rough)
        dT = ((state.heat_prod_w - loss_w) * dt) / c_core
        state.t_core_c += dT

        skin_target = clamp(ambient + 0.45 * (state.t_core_c - ambient) + 2.0 * state.skin_bloodflow_arb, 10.0, 40.0)
        state.t_skin_leg_c += (skin_target - state.t_skin_leg_c) * (dt / 120.0)

