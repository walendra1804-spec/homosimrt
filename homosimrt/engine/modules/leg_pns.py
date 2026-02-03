from __future__ import annotations

from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, clamp


class LegPnsModule:
    def __init__(self, profile: PatientProfile):
        self._profile = profile

    def step(self, state: PhysiologyState, dt: float, *, activity: ActivityInput) -> None:
        sev = clamp(state.sensory_loss_leg, 0.0, 1.0)

        cv_motor = 50.0 * (1.0 - 0.6 * sev)
        cv_sensory = 55.0 * (1.0 - 0.75 * sev)
        state.cv_motor_leg_ms += (cv_motor - state.cv_motor_leg_ms) * (dt / 0.5)
        state.cv_sensory_leg_ms += (cv_sensory - state.cv_sensory_leg_ms) * (dt / 0.5)

        reflex = clamp(1.0 - 0.8 * sev, 0.0, 2.0)
        state.reflex_gain_ankle += (reflex - state.reflex_gain_ankle) * (dt / 0.7)

        state.pain_threshold_leg_arb = 1.0 + 1.5 * sev

        intensity = clamp(activity.intensity, 0.0, 1.0)
        if activity.mode == "rest":
            base = 0.05 * intensity
        elif activity.mode == "walk":
            base = 0.25 + 0.55 * intensity
        else:
            base = 0.45 + 0.70 * intensity

        extra_effort = 0.0 + 0.25 * sev * intensity
        target_act = clamp(base + extra_effort, 0.0, 1.0)

        state.muscle_activation_calf += (target_act - state.muscle_activation_calf) * (dt / 0.25)
        state.muscle_activation_thigh += (target_act - state.muscle_activation_thigh) * (dt / 0.25)

        state.o2_demand_leg_ml_min = 200.0 + 6.0 * state.leg_work_w + 80.0 * sev * intensity

