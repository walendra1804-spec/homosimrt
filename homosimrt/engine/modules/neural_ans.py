from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class NeuralAnsModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        map_target = float(self._profile.baseline_map_mmhg)
        map_err = map_target - state.map_mmhg

        baro = clamp(0.5 + 0.01 * (state.map_mmhg - map_target), 0.0, 1.0)
        chemo = clamp(0.2 + 0.02 * (state.paco2_mmhg - 40.0) - 0.01 * (state.pao2_mmhg - 95.0), 0.0, 1.0)
        state.baro_afferent = baro
        state.chemo_afferent = chemo

        drive = clamp(0.25 + 0.003 * (-map_err) + 0.35 * clamp(activity.intensity, 0.0, 1.0), 0.0, 1.0)
        relax = clamp(0.35 + 0.003 * (map_err) - 0.15 * clamp(activity.intensity, 0.0, 1.0), 0.0, 1.0)

        tau = 1.0
        state.symp_tone += (drive - state.symp_tone) * (dt / tau)
        state.para_tone += (relax - state.para_tone) * (dt / tau)

        state.symp_tone = clamp(state.symp_tone, 0.0, 1.0)
        state.para_tone = clamp(state.para_tone, 0.0, 1.0)

