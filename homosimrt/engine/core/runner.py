from __future__ import annotations

import copy
import threading
import time
from dataclasses import dataclass

from homosimrt.engine.core.ringbuffer import RingBuffer
from homosimrt.engine.telemetry import TelemetryConfig, TelemetryServer
from homosimrt.engine.modules.cardio import CardioModule
from homosimrt.engine.modules.digestive import DigestiveModule
from homosimrt.engine.modules.leg_pns import LegPnsModule
from homosimrt.engine.modules.liver import LiverModule
from homosimrt.engine.modules.metabolic import MetabolicModule
from homosimrt.engine.modules.neural_ans import NeuralAnsModule
from homosimrt.engine.modules.renal import RenalModule
from homosimrt.engine.modules.resp import RespModule
from homosimrt.engine.modules.thermal import ThermalModule
from homosimrt.engine.state.models import ActivityInput, PatientProfile, PhysiologyState, Scenario


@dataclass(frozen=True, slots=True)
class Snapshot:
    t_sim_s: float
    state: PhysiologyState
    paused: bool
    speed: float


class SimulationRunner:
    def __init__(
        self,
        *,
        profile: PatientProfile,
        scenario: Scenario,
        telemetry: TelemetryConfig | None = TelemetryConfig(),
    ):
        self._profile = profile
        self._scenario = scenario
        self._event_index = 0

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        self._paused = False
        self._speed = 1.0
        self._activity = ActivityInput(mode="walk", intensity=0.35)
        self._neuropathy = float(profile.neuropathy_severity)

        self._t_sim = 0.0
        self._state = self._initial_state(profile)

        self._buf = RingBuffer[PhysiologyState](maxlen=60000)  # up to 5 minutes at 200 Hz
        self._last_snapshot: Snapshot | None = None

        self._modules_fast = [
            NeuralAnsModule(profile),
            LegPnsModule(profile),
            CardioModule(profile),
            RespModule(profile),
        ]
        self._modules_slow = [
            ThermalModule(profile),
            MetabolicModule(profile),
            DigestiveModule(profile),
            LiverModule(profile),
            RenalModule(profile),
        ]

        self._slow_accum = 0.0

        self._telemetry_cfg = telemetry
        self._telemetry: TelemetryServer | None = None

    def _initial_state(self, profile: PatientProfile) -> PhysiologyState:
        s = PhysiologyState()
        s.hr_bpm = profile.baseline_hr_bpm
        s.map_mmhg = profile.baseline_map_mmhg
        s.rr_bpm = profile.baseline_rr_bpm
        s.t_core_c = profile.baseline_t_core_c
        s.glucose_mgdl = profile.baseline_glucose_mgdl
        return s

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        if self._telemetry_cfg is not None:
            self._telemetry = TelemetryServer(config=self._telemetry_cfg, get_payload=self._telemetry_payload)
            if not self._telemetry.start():
                self._telemetry = None
        self._thread = threading.Thread(target=self._run, name="sim", daemon=True)
        self._thread.start()

    def telemetry_port(self) -> int | None:
        if self._telemetry_cfg is None or self._telemetry is None:
            return None
        return int(self._telemetry_cfg.port)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None
        if self._telemetry is not None:
            self._telemetry.stop()
        self._telemetry = None

    def toggle_pause(self) -> None:
        with self._lock:
            self._paused = not self._paused

    def reset(self) -> None:
        with self._lock:
            self._t_sim = 0.0
            self._state = self._initial_state(self._profile)
            self._buf.clear()
            self._last_snapshot = None
            self._event_index = 0

    def set_speed(self, speed: float) -> None:
        with self._lock:
            self._speed = max(0.05, float(speed))

    def set_activity(self, *, mode: str, intensity: float) -> None:
        with self._lock:
            self._activity = ActivityInput(mode=str(mode), intensity=float(intensity))

    def set_neuropathy(self, severity: float) -> None:
        with self._lock:
            self._neuropathy = max(0.0, min(1.0, float(severity)))

    def get_snapshot(self) -> Snapshot | None:
        with self._lock:
            if self._last_snapshot is None:
                return None
            return Snapshot(
                t_sim_s=self._last_snapshot.t_sim_s,
                state=copy.deepcopy(self._last_snapshot.state),
                paused=self._last_snapshot.paused,
                speed=self._last_snapshot.speed,
            )

    def get_window(self, *, last_seconds: float, max_points: int) -> dict[str, list[float]] | None:
        with self._lock:
            if self._last_snapshot is None:
                return None
            t_now = self._last_snapshot.t_sim_s
            items = self._buf.window(t_min=max(0.0, t_now - float(last_seconds)))
        if not items:
            return None

        stride = max(1, len(items) // max(1, int(max_points)))
        items = items[::stride]

        t = [x.t for x in items]
        st = [x.value for x in items]

        def series(getter):
            return [float(getter(s)) for s in st]

        return {
            "t": t,
            "HR": series(lambda s: s.hr_bpm),
            "MAP": series(lambda s: s.map_mmhg),
            "SpO2": series(lambda s: 100.0 * s.sao2),
            "RR": series(lambda s: s.rr_bpm),
            "Glucose": series(lambda s: s.glucose_mgdl),
            "CV_motor_leg": series(lambda s: s.cv_motor_leg_ms),
            "ReflexGain_ankle": series(lambda s: s.reflex_gain_ankle),
            "LegWorkRate": series(lambda s: s.leg_work_w),
        }

    def _run(self) -> None:
        dt_sim = 0.005  # 5 ms (fast loop, stable fixed step)
        dt_slow = 0.25  # 4 Hz for slow modules
        wall_last = time.perf_counter()

        while not self._stop.is_set():
            wall_now = time.perf_counter()
            wall_dt = wall_now - wall_last
            wall_last = wall_now

            with self._lock:
                paused = self._paused
                speed = self._speed
                activity = self._activity
                neuropathy = self._neuropathy

            if paused:
                time.sleep(0.01)
                with self._lock:
                    self._last_snapshot = Snapshot(self._t_sim, copy.deepcopy(self._state), True, speed)
                continue

            sim_advance = max(0.0, min(0.05, wall_dt)) * speed
            steps = max(1, int(sim_advance / dt_sim))
            for _ in range(steps):
                with self._lock:
                    self._apply_scenario_events_locked()
                    self._state.leg_work_w = activity.normalized_work_w(self._profile.weight_kg)
                    self._state.sensory_loss_leg = neuropathy

                    # Fast modules
                    for module in self._modules_fast:
                        module.step(self._state, dt_sim, activity=activity)

                    # Slow modules (multi-rate)
                    self._slow_accum += dt_sim
                    if self._slow_accum >= dt_slow:
                        slow_dt = self._slow_accum
                        self._slow_accum = 0.0
                        for module in self._modules_slow:
                            module.step(self._state, slow_dt, activity=activity)

                    self._state.enforce_invariants()
                    self._t_sim += dt_sim
                    self._buf.append(self._t_sim, copy.deepcopy(self._state))
                    self._last_snapshot = Snapshot(self._t_sim, copy.deepcopy(self._state), False, speed)

            time.sleep(0.001)

    def _telemetry_payload(self) -> dict | None:
        snap = self.get_snapshot()
        if snap is None:
            return None
        s = snap.state
        return {
            "t": float(snap.t_sim_s),
            "paused": bool(snap.paused),
            "speed": float(snap.speed),
            "HR": float(s.hr_bpm),
            "MAP": float(s.map_mmhg),
            "SpO2": float(s.sao2),
            "RR": float(s.rr_bpm),
            "Glucose": float(s.glucose_mgdl),
            "UrineFlow": float(s.urine_ml_min),
            "T_core": float(s.t_core_c),
            "Neuropathy": float(s.sensory_loss_leg),
            "CV_motor_leg": float(s.cv_motor_leg_ms),
            "CV_sensory_leg": float(s.cv_sensory_leg_ms),
            "ReflexGain_ankle": float(s.reflex_gain_ankle),
            "LegWorkRate": float(s.leg_work_w),
            "GutCarbs_g": float(s.gut_carbs_g),
            "LiverGlycogen_g": float(s.liver_glycogen_g),
        }

    def _apply_scenario_events_locked(self) -> None:
        while self._event_index < len(self._scenario.events):
            ev = self._scenario.events[self._event_index]
            if float(ev.t_s) > self._t_sim:
                break
            self._apply_event_locked(ev)
            self._event_index += 1

    def _apply_event_locked(self, ev) -> None:
        if ev.action == "set_activity":
            mode = str(ev.payload.get("mode", self._activity.mode))
            intensity = float(ev.payload.get("intensity", self._activity.intensity))
            self._activity = ActivityInput(mode=mode, intensity=intensity)
            return
        if ev.action == "set_neuropathy":
            severity = float(ev.payload.get("severity", self._neuropathy))
            self._neuropathy = max(0.0, min(1.0, severity))
            return
        if ev.action == "meal":
            carbs_g = float(ev.payload.get("carbs_g", 0.0))
            self._state.gut_carbs_g += max(0.0, carbs_g)
            return
        if ev.action == "intake_water":
            ml = float(ev.payload.get("ml", 0.0))
            self._state.v_plasma_l += max(0.0, ml) / 1000.0 * 0.25
            self._state.v_interstitial_l += max(0.0, ml) / 1000.0 * 0.75
            return
