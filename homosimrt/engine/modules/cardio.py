from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class CardioModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        intensity = clamp(activity.intensity, 0.0, 1.0)
        symp = state.symp_tone
        para = state.para_tone

        hr_target = self._profile.baseline_hr_bpm * (1.0 + 0.9 * intensity) + 40.0 * symp - 25.0 * para
        hr_target = clamp(hr_target, 40.0, 190.0)
        state.hr_bpm += (hr_target - state.hr_bpm) * (dt / 1.2)

        sv_target = 70.0 + 25.0 * symp - 10.0 * para - 5.0 * intensity
        sv_target *= clamp(state.v_plasma_l / 3.0, 0.6, 1.2)
        sv_target = clamp(sv_target, 30.0, 140.0)
        state.sv_ml += (sv_target - state.sv_ml) * (dt / 2.0)

        state.co_l_min = (state.hr_bpm * state.sv_ml) / 1000.0

        r_target = 18.0 + 10.0 * para - 14.0 * symp - 4.0 * intensity
        r_target = clamp(r_target, 6.0, 30.0)
        state.r_sys_mmhg_min_l += (r_target - state.r_sys_mmhg_min_l) * (dt / 3.0)

        map_target = state.co_l_min * state.r_sys_mmhg_min_l
        state.map_mmhg += (map_target - state.map_mmhg) * (dt / 0.8)

        pulse = clamp(35.0 + 0.4 * state.sv_ml, 20.0, 80.0)
        state.p_sys_mmhg = state.map_mmhg + 0.55 * pulse
        state.p_dia_mmhg = state.map_mmhg - 0.45 * pulse

