from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class RespModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        intensity = clamp(activity.intensity, 0.0, 1.0)
        chemo = state.chemo_afferent

        rr_target = self._profile.baseline_rr_bpm + 20.0 * intensity + 18.0 * chemo
        rr_target = clamp(rr_target, 6.0, 50.0)
        state.rr_bpm += (rr_target - state.rr_bpm) * (dt / 2.0)

        vt_target = 500.0 + 700.0 * intensity + 250.0 * chemo
        vt_target = clamp(vt_target, 250.0, 2000.0)
        state.vt_ml += (vt_target - state.vt_ml) * (dt / 3.0)

        state.ve_l_min = (state.rr_bpm * state.vt_ml) / 1000.0

        paco2_target = 40.0 - 6.0 * clamp((state.ve_l_min - 6.0) / 10.0, 0.0, 1.0)
        state.paco2_mmhg += (paco2_target - state.paco2_mmhg) * (dt / 6.0)
        state.paco2_mmhg = clamp(state.paco2_mmhg, 25.0, 70.0)

        pao2_target = 95.0 - 3.0 * intensity
        state.pao2_mmhg += (pao2_target - state.pao2_mmhg) * (dt / 8.0)
        state.pao2_mmhg = clamp(state.pao2_mmhg, 50.0, 110.0)

        state.sao2 = clamp(0.90 + 0.0012 * (state.pao2_mmhg - 60.0), 0.0, 1.0)
        state.ph = clamp(7.40 - 0.01 * (state.paco2_mmhg - 40.0) - 0.005 * (state.lactate_mmol_l - 1.0), 7.0, 7.6)

