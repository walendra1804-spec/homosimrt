from __future__ import annotations

import argparse
import json
import math
import socket
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path


def _require_panda3d():
    try:
        from direct.showbase.ShowBase import ShowBase  # type: ignore
        from panda3d.core import (  # type: ignore
            AmbientLight,
            DirectionalLight,
            Filename,
            LineSegs,
            NodePath,
            TransparencyAttrib,
            loadPrcFileData,
            Vec3,
            Vec4,
        )
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "Missing Panda3D. Install: python -m pip install panda3d panda3d-gltf"
        ) from e
    return (
        ShowBase,
        AmbientLight,
        DirectionalLight,
        Filename,
        LineSegs,
        NodePath,
        TransparencyAttrib,
        loadPrcFileData,
        Vec3,
        Vec4,
    )


@dataclass(slots=True)
class TelemetryState:
    t: float = 0.0
    paused: bool = False
    speed: float = 1.0
    hr: float = 70.0
    map: float = 90.0
    spo2: float = 0.97
    rr: float = 12.0
    glucose: float = 90.0
    urine: float = 1.0
    t_core: float = 37.0
    neuropathy: float = 0.0
    cv_motor: float = 50.0
    cv_sensory: float = 55.0
    reflex: float = 1.0
    leg_work: float = 0.0
    gut_carbs: float = 0.0
    liver_gly: float = 90.0


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def organ_color_ok_warn_bad(value: float, *, ok_lo: float, ok_hi: float, bad_lo: float, bad_hi: float):
    if ok_lo <= value <= ok_hi:
        return (0.25, 0.85, 0.45, 1.0)
    if value <= bad_lo or value >= bad_hi:
        return (0.90, 0.25, 0.25, 1.0)
    if value < ok_lo:
        t = (ok_lo - value) / max(1e-9, ok_lo - bad_lo)
    else:
        t = (value - ok_hi) / max(1e-9, bad_hi - ok_hi)
    t = clamp(t, 0.0, 1.0)
    return (lerp(0.95, 0.90, t), lerp(0.85, 0.25, t), lerp(0.20, 0.25, t), 1.0)


def neuropathy_color(sev: float):
    t = clamp(sev, 0.0, 1.0)
    return (lerp(0.20, 0.90, t), lerp(0.85, 0.25, t), lerp(0.25, 0.25, t), 1.0)


class TelemetryClient:
    def __init__(self, *, host: str, port: int):
        self._host = host
        self._port = port
        self._lock = threading.Lock()
        self._state = TelemetryState()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="telemetry-client", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._thread = None

    def snapshot(self) -> TelemetryState:
        with self._lock:
            return replace(self._state)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                sock = socket.create_connection((self._host, self._port), timeout=2.0)
                sock.settimeout(1.0)
            except OSError:
                time.sleep(0.5)
                continue

            buf = b""
            try:
                while not self._stop.is_set():
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            if not line.strip():
                                continue
                            try:
                                data = json.loads(line.decode("utf-8", errors="replace"))
                            except json.JSONDecodeError:
                                continue
                            self._apply(data)
                    except socket.timeout:
                        continue
            finally:
                try:
                    sock.close()
                except Exception:
                    pass

    def _apply(self, data: dict) -> None:
        with self._lock:
            s = self._state
            s.t = float(data.get("t", s.t))
            s.paused = bool(data.get("paused", s.paused))
            s.speed = float(data.get("speed", s.speed))
            s.hr = float(data.get("HR", s.hr))
            s.map = float(data.get("MAP", s.map))
            s.spo2 = float(data.get("SpO2", s.spo2))
            s.rr = float(data.get("RR", s.rr))
            s.glucose = float(data.get("Glucose", s.glucose))
            s.urine = float(data.get("UrineFlow", s.urine))
            s.t_core = float(data.get("T_core", s.t_core))
            s.neuropathy = float(data.get("Neuropathy", s.neuropathy))
            s.cv_motor = float(data.get("CV_motor_leg", s.cv_motor))
            s.cv_sensory = float(data.get("CV_sensory_leg", s.cv_sensory))
            s.reflex = float(data.get("ReflexGain_ankle", s.reflex))
            s.leg_work = float(data.get("LegWorkRate", s.leg_work))
            s.gut_carbs = float(data.get("GutCarbs_g", s.gut_carbs))
            s.liver_gly = float(data.get("LiverGlycogen_g", s.liver_gly))


class ViewerApp:
    def __init__(self, *, model_path: Path, host: str, port: int, fast: bool):
        (
            ShowBase,
            AmbientLight,
            DirectionalLight,
            Filename,
            LineSegs,
            NodePath,
            TransparencyAttrib,
            loadPrcFileData,
            Vec3,
            Vec4,
        ) = _require_panda3d()

        # Performance defaults (applied before ShowBase creates the window).
        if fast:
            loadPrcFileData("", "sync-video 1")  # vsync
            loadPrcFileData("", "show-frame-rate-meter 1")
            loadPrcFileData("", "framebuffer-multisample 0")
            loadPrcFileData("", "multisamples 0")
            loadPrcFileData("", "texture-anisotropic-degree 0")
            loadPrcFileData("", "textures-power-2 none")

        self._Vec3 = Vec3
        self._Vec4 = Vec4
        self._LineSegs = LineSegs
        self._TransparencyAttrib = TransparencyAttrib
        self._Filename = Filename

        self.base = ShowBase(windowType="onscreen")
        self.base.disableMouse()

        self.client = TelemetryClient(host=host, port=port)
        self.client.start()

        # Lighting
        alight = AmbientLight("ambient")
        alight.setColor(Vec4(0.20, 0.20, 0.22, 1.0))
        alnp = self.base.render.attachNewNode(alight)
        self.base.render.setLight(alnp)

        dlight = DirectionalLight("dir")
        dlight.setColor(Vec4(0.95, 0.95, 0.95, 1.0))
        dlnp = self.base.render.attachNewNode(dlight)
        dlnp.setHpr(35, -55, 0)
        self.base.render.setLight(dlnp)

        # Model
        fn = Filename.fromOsSpecific(str(model_path.resolve()))
        self.model = self.base.loader.loadModel(fn)
        if self.model is None:
            raise RuntimeError(f"Failed to load model: {model_path}")
        self.model.reparentTo(self.base.render)
        if fast:
            # Many glb models are high-poly + textured; turning off textures helps a lot.
            self.model.setTextureOff(1)

        # Center + scale
        minb, maxb = self.model.getTightBounds()
        center = (minb + maxb) * 0.5
        extent = max(maxb.x - minb.x, maxb.y - minb.y, maxb.z - minb.z, 1e-3)
        scale = 1.6 / extent
        self.model.setPos(-center)
        self.model.setScale(scale)

        # Camera orbit controls
        self.yaw = 20.0
        self.pitch = -10.0
        self.dist = 3.0
        self.target = Vec3(0.0, 0.0, 0.85)
        self._dragging = False
        self._last_mouse = (0, 0)

        self.base.accept("mouse1", self._mouse_down)
        self.base.accept("mouse1-up", self._mouse_up)
        self.base.accept("wheel_up", lambda: self._zoom(-0.15))
        self.base.accept("wheel_down", lambda: self._zoom(0.15))

        # Overlay organs + leg nerves (simple proxy geometry, colored by telemetry)
        self.organs: dict[str, NodePath] = {}
        sphere = self.base.loader.loadModel("models/misc/sphere")
        if not fast:
            sphere.setTransparency(TransparencyAttrib.MAlpha)

        def add_sphere(name: str, pos: Vec3, r: float, color: tuple[float, float, float, float]):
            n = sphere.copyTo(self.base.render)
            n.setPos(pos)
            n.setScale(r)
            # Avoid transparency sorting in fast mode.
            if fast:
                n.setColor(Vec4(color[0], color[1], color[2], 1.0))
            else:
                n.setColor(Vec4(*color))
            n.setTwoSided(True)
            self.organs[name] = n

        add_sphere("brain", Vec3(0.0, 0.1, 1.55), 0.12, (0.3, 0.9, 0.4, 0.75))
        add_sphere("lung_l", Vec3(-0.18, 0.12, 1.18), 0.14, (0.3, 0.9, 0.4, 0.60))
        add_sphere("lung_r", Vec3(0.18, 0.12, 1.18), 0.14, (0.3, 0.9, 0.4, 0.60))
        add_sphere("heart", Vec3(0.06, 0.18, 1.00), 0.10, (0.3, 0.9, 0.4, 0.85))
        add_sphere("liver", Vec3(0.18, 0.20, 0.86), 0.16, (0.3, 0.9, 0.4, 0.55))
        add_sphere("gut", Vec3(-0.08, 0.20, 0.76), 0.15, (0.3, 0.9, 0.4, 0.55))
        add_sphere("kidney_l", Vec3(-0.18, 0.12, 0.80), 0.10, (0.3, 0.9, 0.4, 0.70))
        add_sphere("kidney_r", Vec3(0.18, 0.12, 0.80), 0.10, (0.3, 0.9, 0.4, 0.70))

        # Leg nerves as lines
        self.nerve_np = self.base.render.attachNewNode("nerves")
        self.nerve_lines: NodePath | None = None
        self._build_nerves()
        self._set_nerve_color(color=(0.2, 0.8, 0.3, 1.0))

        self.base.taskMgr.add(self._update_task, "update")
        self._apply_camera()

    def _build_nerves(self) -> None:
        if self.nerve_lines is not None:
            try:
                self.nerve_lines.removeNode()
            except Exception:
                pass
            self.nerve_lines = None

        ls = self._LineSegs()
        ls.setThickness(6.0)
        ls.setColor(self._Vec4(0.2, 0.8, 0.3, 1.0))

        def seg(a, b):
            ls.moveTo(a)
            ls.drawTo(b)

        seg(self._Vec3(0.0, 0.1, 0.95), self._Vec3(-0.12, 0.10, 0.60))
        seg(self._Vec3(-0.12, 0.10, 0.60), self._Vec3(-0.10, 0.12, 0.15))
        seg(self._Vec3(0.0, 0.1, 0.95), self._Vec3(0.12, 0.10, 0.60))
        seg(self._Vec3(0.12, 0.10, 0.60), self._Vec3(0.10, 0.12, 0.15))

        node = ls.create()
        self.nerve_lines = self.nerve_np.attachNewNode(node)

    def _set_nerve_color(self, *, color: tuple[float, float, float, float]) -> None:
        if self.nerve_lines is None:
            return
        self.nerve_lines.setColor(self._Vec4(*color))

    def _mouse_down(self) -> None:
        self._dragging = True
        if self.base.mouseWatcherNode.hasMouse():
            m = self.base.mouseWatcherNode.getMouse()
            self._last_mouse = (m.x, m.y)

    def _mouse_up(self) -> None:
        self._dragging = False

    def _zoom(self, delta: float) -> None:
        self.dist = clamp(self.dist + delta, 1.4, 8.0)
        self._apply_camera()

    def _apply_camera(self) -> None:
        yaw = math.radians(self.yaw)
        pitch = math.radians(self.pitch)
        cp = math.cos(pitch)
        sp = math.sin(pitch)
        cy = math.cos(yaw)
        sy = math.sin(yaw)
        cam = self._Vec3(self.dist * cp * sy, -self.dist * cp * cy, self.dist * sp) + self.target
        self.base.camera.setPos(cam)
        self.base.camera.lookAt(self.target)

    def _update_task(self, task):  # noqa: ANN001
        if self._dragging and self.base.mouseWatcherNode.hasMouse():
            m = self.base.mouseWatcherNode.getMouse()
            dx = float(m.x - self._last_mouse[0])
            dy = float(m.y - self._last_mouse[1])
            self._last_mouse = (m.x, m.y)
            self.yaw += dx * 120.0
            self.pitch += dy * 80.0
            self.pitch = clamp(self.pitch, -60.0, 30.0)
            self._apply_camera()

        s = self.client.snapshot()
        col_lung = organ_color_ok_warn_bad(s.spo2, ok_lo=0.95, ok_hi=1.0, bad_lo=0.82, bad_hi=1.0)
        col_brain = col_lung
        col_heart = organ_color_ok_warn_bad(s.hr, ok_lo=55.0, ok_hi=120.0, bad_lo=35.0, bad_hi=180.0)
        col_kidney = organ_color_ok_warn_bad(s.urine, ok_lo=0.5, ok_hi=3.0, bad_lo=0.0, bad_hi=8.0)
        col_liver = organ_color_ok_warn_bad(s.glucose, ok_lo=75.0, ok_hi=120.0, bad_lo=45.0, bad_hi=250.0)
        col_gut = (0.35, 0.55, 0.95, 0.55) if s.gut_carbs > 1.0 else (0.25, 0.25, 0.25, 0.55)
        col_nerve = neuropathy_color(s.neuropathy)

        self.organs["brain"].setColor(self._Vec4(*col_brain))
        self.organs["lung_l"].setColor(self._Vec4(*col_lung))
        self.organs["lung_r"].setColor(self._Vec4(*col_lung))
        # pulse heart
        pulse = 1.0 + 0.10 * math.sin(2.0 * math.pi * (s.hr / 60.0) * max(0.0, s.t))
        self.organs["heart"].setScale(0.10 * pulse)
        self.organs["heart"].setColor(self._Vec4(*col_heart))
        self.organs["kidney_l"].setColor(self._Vec4(*col_kidney))
        self.organs["kidney_r"].setColor(self._Vec4(*col_kidney))
        self.organs["liver"].setColor(self._Vec4(*col_liver))
        self.organs["gut"].setColor(self._Vec4(*col_gut))

        # nerves (color only)
        self._set_nerve_color(color=(*col_nerve[:3], 1.0))

        return task.cont

    def run(self) -> None:
        try:
            self.base.run()
        finally:
            self.client.stop()


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="homosimrt-3d", description="HomoSimRT realistic 3D viewer (Panda3D).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model", required=True, help="Path to a .glb/.gltf model (e.g. ai_girl.glb).")
    parser.add_argument("--fast", action="store_true", help="Prefer performance (vsync, no textures, opaque overlays).")
    args = parser.parse_args(argv)

    model_path = Path(args.model)
    if not model_path.is_file():
        raise SystemExit(f"Model not found: {model_path}")

    app = ViewerApp(model_path=model_path, host=str(args.host), port=int(args.port), fast=bool(args.fast))
    app.run()


if __name__ == "__main__":
    run()
