from __future__ import annotations

from dataclasses import dataclass, field


def clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


@dataclass(slots=True)
class PatientProfile:
    age_years: float = 30.0
    height_cm: float = 170.0
    weight_kg: float = 70.0
    sex: str = "unspecified"

    neuropathy_severity: float = 0.0  # 0..1
    insulin_sensitivity: float = 1.0  # multiplier

    baseline_hr_bpm: float = 70.0
    baseline_map_mmhg: float = 90.0
    baseline_rr_bpm: float = 12.0
    baseline_t_core_c: float = 37.0
    baseline_glucose_mgdl: float = 90.0


@dataclass(slots=True)
class ActivityInput:
    mode: str = "rest"  # rest|walk|run
    intensity: float = 0.0  # 0..1

    def normalized_work_w(self, weight_kg: float) -> float:
        intensity = clamp(self.intensity, 0.0, 1.0)
        if self.mode == "rest":
            return 5.0 * intensity
        if self.mode == "walk":
            return (50.0 + 150.0 * intensity) * (weight_kg / 70.0)
        if self.mode == "run":
            return (150.0 + 450.0 * intensity) * (weight_kg / 70.0)
        return (50.0 * intensity) * (weight_kg / 70.0)


@dataclass(slots=True)
class PhysiologyState:
    # Hemodynamics
    hr_bpm: float = 70.0
    sv_ml: float = 70.0
    co_l_min: float = 5.0
    map_mmhg: float = 90.0
    p_sys_mmhg: float = 120.0
    p_dia_mmhg: float = 80.0
    r_sys_mmhg_min_l: float = 18.0
    c_art_ml_mmhg: float = 1.5

    # Fluids/electrolytes (very simplified)
    v_plasma_l: float = 3.0
    v_interstitial_l: float = 11.0
    v_intra_l: float = 28.0
    na_plasma_mmol_l: float = 140.0
    k_plasma_mmol_l: float = 4.0
    osm_plasma_mosm_kg: float = 285.0
    urine_ml_min: float = 1.0

    # Respiration / blood gases (simplified)
    rr_bpm: float = 12.0
    vt_ml: float = 500.0
    ve_l_min: float = 6.0
    pao2_mmhg: float = 95.0
    paco2_mmhg: float = 40.0
    sao2: float = 0.97
    ph: float = 7.40

    # Metabolic/endocrine
    glucose_mgdl: float = 90.0
    insulin_arb: float = 10.0
    glucagon_arb: float = 1.0
    lactate_mmol_l: float = 1.0
    heat_prod_w: float = 80.0

    # GI / liver (very simplified)
    gut_carbs_g: float = 0.0
    gut_absorb_g_min: float = 0.0
    liver_glycogen_g: float = 90.0

    # Neural/ANS (0..1)
    symp_tone: float = 0.25
    para_tone: float = 0.35
    baro_afferent: float = 0.5
    chemo_afferent: float = 0.2

    # Thermal
    t_core_c: float = 37.0
    t_skin_leg_c: float = 33.0
    sweat_g_min: float = 0.0
    skin_bloodflow_arb: float = 0.3

    # Leg PNS + muscle
    cv_motor_leg_ms: float = 50.0
    cv_sensory_leg_ms: float = 55.0
    reflex_gain_ankle: float = 1.0
    sensory_loss_leg: float = 0.0
    pain_threshold_leg_arb: float = 1.0
    muscle_activation_calf: float = 0.0
    muscle_activation_thigh: float = 0.0
    leg_work_w: float = 0.0
    o2_demand_leg_ml_min: float = 250.0

    # Environment (v1: fixed; later: scenario driven)
    ambient_temp_c: float = 24.0

    def enforce_invariants(self) -> None:
        self.sao2 = clamp(self.sao2, 0.0, 1.0)
        self.hr_bpm = clamp(self.hr_bpm, 25.0, 220.0)
        self.rr_bpm = clamp(self.rr_bpm, 2.0, 80.0)
        self.v_plasma_l = max(0.1, self.v_plasma_l)
        self.v_interstitial_l = max(0.1, self.v_interstitial_l)
        self.v_intra_l = max(0.1, self.v_intra_l)
        self.urine_ml_min = clamp(self.urine_ml_min, 0.0, 20.0)
        self.na_plasma_mmol_l = clamp(self.na_plasma_mmol_l, 110.0, 170.0)
        self.k_plasma_mmol_l = clamp(self.k_plasma_mmol_l, 2.0, 7.5)
        self.glucose_mgdl = clamp(self.glucose_mgdl, 20.0, 600.0)
        self.lactate_mmol_l = clamp(self.lactate_mmol_l, 0.2, 25.0)
        self.gut_carbs_g = max(0.0, self.gut_carbs_g)
        self.gut_absorb_g_min = clamp(self.gut_absorb_g_min, 0.0, 20.0)
        self.liver_glycogen_g = clamp(self.liver_glycogen_g, 0.0, 200.0)
        self.t_core_c = clamp(self.t_core_c, 30.0, 42.0)
        self.t_skin_leg_c = clamp(self.t_skin_leg_c, 10.0, 40.0)
        self.symp_tone = clamp(self.symp_tone, 0.0, 1.0)
        self.para_tone = clamp(self.para_tone, 0.0, 1.0)
        self.sensory_loss_leg = clamp(self.sensory_loss_leg, 0.0, 1.0)
        self.reflex_gain_ankle = clamp(self.reflex_gain_ankle, 0.0, 2.0)
        self.muscle_activation_calf = clamp(self.muscle_activation_calf, 0.0, 1.0)
        self.muscle_activation_thigh = clamp(self.muscle_activation_thigh, 0.0, 1.0)
        self.leg_work_w = max(0.0, self.leg_work_w)


@dataclass(slots=True)
class ScenarioEvent:
    t_s: float
    action: str
    payload: dict = field(default_factory=dict)


@dataclass(slots=True)
class Scenario:
    events: list[ScenarioEvent]
