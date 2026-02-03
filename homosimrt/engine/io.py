from __future__ import annotations

import json
from pathlib import Path

from homosimrt.engine.state.models import PatientProfile, Scenario, ScenarioEvent


def load_patient_profile(path: str | Path) -> PatientProfile:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return PatientProfile(**data)


def load_scenario(path: str | Path) -> Scenario:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    events = [ScenarioEvent(**e) for e in data.get("events", [])]
    events.sort(key=lambda e: float(e.t_s))
    return Scenario(events=events)

