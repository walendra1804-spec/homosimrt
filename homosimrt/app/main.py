from __future__ import annotations

import argparse
from pathlib import Path

from homosimrt.app.ui import run_gui
from homosimrt.engine.io import load_patient_profile, load_scenario


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="homosimrt", description="HomoSimRT desktop simulator (v1 skeleton).")
    parser.add_argument("--profile", default=str(Path("homosimrt") / "scenarios" / "patient_default.json"))
    parser.add_argument("--scenario", default=str(Path("homosimrt") / "scenarios" / "scenario_walk.json"))
    args = parser.parse_args(argv)

    profile = load_patient_profile(args.profile)
    scenario = load_scenario(args.scenario)
    run_gui(profile=profile, scenario=scenario)
