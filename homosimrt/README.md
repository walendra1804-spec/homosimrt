# HomoSimRT

Desktop, real-time (stable) human physiology simulator for experiments, with a focus on whole-body homeostasis plus leg peripheral nerve + reflex + neuropathy controls.

## Requirements

- Python 3.11+
- Optional GUI dependency: `dearpygui`
- Optional compute backend: `taichi` (not required for v1)
- Optional 3D viewer: `pyglet` (requires a working OpenGL driver)

Install:

- `python -m pip install -r homosimrt/requirements.txt`

Run:

- From repo root: `cd ..; python -m homosimrt`
- Or install editable (then run from anywhere): `python -m pip install -e ".[gui]"` then `python -m homosimrt`

3D viewer:

- Install: `python -m pip install -e ".[view3d]"` (or `pip install pyglet`)
- In the GUI, click `Open 3D Viewer` (it uses a local telemetry stream).
- For realistic `.glb` models (no Blender needed): `python -m pip install -e ".[panda3d]"`, then put your model at `homosimrt/assets/human.glb` (or `homosimrt/assets/ai_girl.glb`) and click `Open 3D Viewer`.

## What’s included (v1 skeleton)

- Multi-rate fixed-step simulation loop (threaded) + snapshot buffer for GUI.
- Minimal, stable placeholder physiology modules (cardio/resp/renal/metabolic/thermal/neural/leg PNS).
- Scenario + patient profile loading (JSON).
- GUI dashboard + plots + leg neuropathy controls (DearPyGui).
