from __future__ import annotations

import argparse
import json
import math
import socket
import threading
import time
from dataclasses import dataclass
from dataclasses import replace


def _require_pyglet():
    try:
        import pyglet  # type: ignore
    except Exception as e:  # pragma: no cover
        raise RuntimeError("Missing dependency 'pyglet'. Install: python -m pip install pyglet") from e
    return pyglet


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


def rgb(r: float, g: float, b: float) -> tuple[float, float, float]:
    return (clamp(r, 0.0, 1.0), clamp(g, 0.0, 1.0), clamp(b, 0.0, 1.0))


def organ_color_ok_warn_bad(value: float, *, ok_lo: float, ok_hi: float, bad_lo: float, bad_hi: float) -> tuple[float, float, float]:
    if ok_lo <= value <= ok_hi:
        return rgb(0.25, 0.85, 0.45)
    if value <= bad_lo or value >= bad_hi:
        return rgb(0.90, 0.25, 0.25)
    if value < ok_lo:
        t = (ok_lo - value) / max(1e-9, ok_lo - bad_lo)
    else:
        t = (value - ok_hi) / max(1e-9, bad_hi - ok_hi)
    t = clamp(t, 0.0, 1.0)
    return rgb(lerp(0.95, 0.90, t), lerp(0.85, 0.25, t), lerp(0.20, 0.25, t))


def neuropathy_color(sev: float) -> tuple[float, float, float]:
    t = clamp(sev, 0.0, 1.0)
    return rgb(lerp(0.20, 0.90, t), lerp(0.85, 0.25, t), lerp(0.25, 0.25, t))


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


def _normalize3(x: float, y: float, z: float) -> tuple[float, float, float]:
    n = math.sqrt(x * x + y * y + z * z)
    if n <= 1e-12:
        return (0.0, 1.0, 0.0)
    return (x / n, y / n, z / n)


def make_uv_sphere_mesh(*, radius: float, segments: int, rings: int) -> tuple[list[float], list[float], list[int]]:
    vertices: list[float] = []
    normals: list[float] = []
    indices: list[int] = []
    for r in range(rings + 1):
        v = r / rings
        phi = v * math.pi
        for s in range(segments + 1):
            u = s / segments
            theta = u * 2.0 * math.pi
            sx = math.sin(phi) * math.cos(theta)
            sy = math.cos(phi)
            sz = math.sin(phi) * math.sin(theta)
            x = radius * sx
            y = radius * sy
            z = radius * sz
            vertices.extend([x, y, z])
            normals.extend([sx, sy, sz])

    stride = segments + 1
    for r in range(rings):
        for s in range(segments):
            i0 = r * stride + s
            i1 = i0 + 1
            i2 = i0 + stride
            i3 = i2 + 1
            indices.extend([i0, i2, i1])
            indices.extend([i1, i2, i3])
    return vertices, normals, indices


def make_cylinder_mesh(*, radius: float, height: float, segments: int) -> tuple[list[float], list[float], list[int]]:
    vertices: list[float] = []
    normals: list[float] = []
    indices: list[int] = []
    half = height * 0.5
    for i in range(segments + 1):
        t = i / segments
        ang = t * 2.0 * math.pi
        cx = math.cos(ang)
        cz = math.sin(ang)
        x = radius * cx
        z = radius * cz
        vertices.extend([x, -half, z])
        vertices.extend([x, +half, z])
        # Side normals
        normals.extend([cx, 0.0, cz])
        normals.extend([cx, 0.0, cz])

    for i in range(segments):
        i0 = i * 2
        i1 = i0 + 1
        i2 = i0 + 2
        i3 = i0 + 3
        indices.extend([i0, i1, i2])
        indices.extend([i2, i1, i3])
    return vertices, normals, indices


def rotate_xyz(p: tuple[float, float, float], *, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> tuple[float, float, float]:
    x, y, z = p
    if rx:
        cx, sx = math.cos(rx), math.sin(rx)
        y, z = (y * cx - z * sx), (y * sx + z * cx)
    if ry:
        cy, sy = math.cos(ry), math.sin(ry)
        x, z = (x * cy + z * sy), (-x * sy + z * cy)
    if rz:
        cz, sz = math.cos(rz), math.sin(rz)
        x, y = (x * cz - y * sz), (x * sz + y * cz)
    return (x, y, z)


def transform_mesh(
    vertices: list[float],
    normals: list[float],
    *,
    translate: tuple[float, float, float],
    scale: float = 1.0,
    rotate: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[list[float], list[float]]:
    tx, ty, tz = translate
    rx, ry, rz = rotate
    out_v: list[float] = []
    out_n: list[float] = []

    for i in range(0, len(vertices), 3):
        px, py, pz = vertices[i], vertices[i + 1], vertices[i + 2]
        nx, ny, nz = normals[i], normals[i + 1], normals[i + 2]

        rpx, rpy, rpz = rotate_xyz((px, py, pz), rx=rx, ry=ry, rz=rz)
        rnx, rny, rnz = rotate_xyz((nx, ny, nz), rx=rx, ry=ry, rz=rz)

        out_v.extend([rpx * scale + tx, rpy * scale + ty, rpz * scale + tz])
        nnx, nny, nnz = _normalize3(rnx, rny, rnz)
        out_n.extend([nnx, nny, nnz])

    return out_v, out_n


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="homosimrt-3d", description="HomoSimRT 3D viewer (telemetry client).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)

    pyglet = _require_pyglet()
    from pyglet import gl  # type: ignore
    from pyglet.math import Mat4, Vec3  # type: ignore
    from pyglet.graphics.shader import Shader, ShaderProgram  # type: ignore

    client = TelemetryClient(host=args.host, port=int(args.port))
    client.start()

    window = pyglet.window.Window(width=960, height=640, caption="HomoSimRT 3D (schematic)", resizable=True)

    vert_src = """
    #version 330
    in vec3 position;
    in vec3 normal;
    in vec3 color;
    uniform mat4 u_mvp;
    uniform vec3 u_light_dir;
    out vec3 v_color;
    out float v_ndotl;
    void main() {
        v_color = color;
        vec3 n = normalize(normal);
        v_ndotl = max(dot(n, normalize(-u_light_dir)), 0.0);
        gl_Position = u_mvp * vec4(position, 1.0);
    }
    """
    frag_src = """
    #version 330
    in vec3 v_color;
    in float v_ndotl;
    out vec4 fragColor;
    void main() {
        float ambient = 0.25;
        float diffuse = 0.85 * v_ndotl;
        vec3 lit = v_color * (ambient + diffuse);
        fragColor = vec4(lit, 1.0);
    }
    """
    program = ShaderProgram(Shader(vert_src, "vertex"), Shader(frag_src, "fragment"))

    batch = pyglet.graphics.Batch()

    sphere_v, sphere_n, sphere_i = make_uv_sphere_mesh(radius=0.08, segments=28, rings=18)
    cyl_v, cyl_n, cyl_i = make_cylinder_mesh(radius=0.03, height=0.60, segments=28)
    nerve_v, nerve_n, nerve_i = make_cylinder_mesh(radius=0.015, height=0.62, segments=22)

    def make_geom(vertices: list[float], normals: list[float], indices: list[int], color: tuple[float, float, float]):
        colors = list(color) * (len(vertices) // 3)
        return program.vertex_list_indexed(
            len(vertices) // 3,
            gl.GL_TRIANGLES,
            indices,
            batch=batch,
            position=("f", vertices),
            normal=("f", normals),
            color=("f", colors),
        )

    # Scene graph (very schematic): body + organs as spheres; legs as cylinders; leg nerves as thin cylinders.
    # We'll "move" objects by rebuilding their vertices with a transform (cheap enough for this simple viewer).
    geoms: list = []

    camera_yaw = 0.4
    camera_pitch = -0.35
    camera_dist = 2.2
    mouse_drag = {"active": False, "x": 0, "y": 0}

    def compute_mvp() -> Mat4:
        aspect = window.width / max(1, window.height)
        # Pyglet 2.x Mat4 helpers differ across minor versions; avoid keyword args.
        try:
            proj = Mat4.perspective_projection(aspect, 0.05, 50.0, 55.0)
        except TypeError:
            proj = Mat4.perspective_projection(aspect=aspect, z_near=0.05, z_far=50.0, fov=55.0)
        cy = math.cos(camera_yaw)
        sy = math.sin(camera_yaw)
        cp = math.cos(camera_pitch)
        sp = math.sin(camera_pitch)
        cam = Vec3(camera_dist * cp * sy, camera_dist * sp, camera_dist * cp * cy)
        try:
            view = Mat4.look_at(cam, Vec3(0.0, 0.15, 0.0), Vec3(0.0, 1.0, 0.0))
        except TypeError:
            view = Mat4.look_at(eye=cam, target=Vec3(0.0, 0.15, 0.0), up=Vec3(0.0, 1.0, 0.0))
        return proj @ view

    def update_scene(_dt: float) -> None:
        nonlocal geoms
        s = client.snapshot()

        col_lung = organ_color_ok_warn_bad(s.spo2, ok_lo=0.95, ok_hi=1.0, bad_lo=0.82, bad_hi=1.0)
        col_brain = col_lung
        col_heart = organ_color_ok_warn_bad(s.hr, ok_lo=55.0, ok_hi=120.0, bad_lo=35.0, bad_hi=180.0)
        col_kidney = organ_color_ok_warn_bad(s.urine, ok_lo=0.5, ok_hi=3.0, bad_lo=0.0, bad_hi=8.0)
        col_liver = organ_color_ok_warn_bad(s.glucose, ok_lo=75.0, ok_hi=120.0, bad_lo=45.0, bad_hi=250.0)
        col_gut = rgb(0.35, 0.55, 0.95) if s.gut_carbs > 1.0 else rgb(0.25, 0.25, 0.25)
        col_nerve = neuropathy_color(s.neuropathy)

        # Rebuild geometries with updated colors/positions (simple, ok for small scene).
        for g in geoms:
            g.delete()
        geoms = []

        body_col = rgb(0.65, 0.66, 0.70)
        bone_col = rgb(0.78, 0.78, 0.80)
        accent = rgb(0.35, 0.40, 0.45)

        # Ground plane (two big triangles)
        ground_pos = [-3.0, -1.00, -3.0, 3.0, -1.00, -3.0, 3.0, -1.00, 3.0, -3.0, -1.00, 3.0]
        ground_nrm = [0.0, 1.0, 0.0] * 4
        ground_idx = [0, 1, 2, 0, 2, 3]
        geoms.append(make_geom(ground_pos, ground_nrm, ground_idx, rgb(0.10, 0.11, 0.14)))

        # Body: head + torso capsule-ish + pelvis
        head_v, head_n = transform_mesh(sphere_v, sphere_n, translate=(0.0, 0.62, 0.0), scale=1.05)
        geoms.append(make_geom(head_v, head_n, sphere_i, body_col))

        torso_v, torso_n = transform_mesh(cyl_v, cyl_n, translate=(0.0, 0.22, 0.0), scale=1.10)
        geoms.append(make_geom(torso_v, torso_n, cyl_i, body_col))
        # Torso caps (spheres)
        cap_top_v, cap_top_n = transform_mesh(sphere_v, sphere_n, translate=(0.0, 0.52, 0.0), scale=1.10)
        cap_bot_v, cap_bot_n = transform_mesh(sphere_v, sphere_n, translate=(0.0, -0.06, 0.0), scale=1.10)
        geoms.append(make_geom(cap_top_v, cap_top_n, sphere_i, body_col))
        geoms.append(make_geom(cap_bot_v, cap_bot_n, sphere_i, body_col))

        pelvis_v, pelvis_n = transform_mesh(sphere_v, sphere_n, translate=(0.0, -0.14, 0.0), scale=1.15)
        geoms.append(make_geom(pelvis_v, pelvis_n, sphere_i, accent))

        # Arms (upper + lower)
        ua_l_v, ua_l_n = transform_mesh(cyl_v, cyl_n, translate=(-0.36, 0.32, 0.0), scale=0.78, rotate=(0.0, 0.0, 0.85))
        ua_r_v, ua_r_n = transform_mesh(cyl_v, cyl_n, translate=(0.36, 0.32, 0.0), scale=0.78, rotate=(0.0, 0.0, -0.85))
        geoms.append(make_geom(ua_l_v, ua_l_n, cyl_i, body_col))
        geoms.append(make_geom(ua_r_v, ua_r_n, cyl_i, body_col))
        la_l_v, la_l_n = transform_mesh(cyl_v, cyl_n, translate=(-0.55, 0.10, 0.0), scale=0.72, rotate=(0.0, 0.0, 0.35))
        la_r_v, la_r_n = transform_mesh(cyl_v, cyl_n, translate=(0.55, 0.10, 0.0), scale=0.72, rotate=(0.0, 0.0, -0.35))
        geoms.append(make_geom(la_l_v, la_l_n, cyl_i, body_col))
        geoms.append(make_geom(la_r_v, la_r_n, cyl_i, body_col))

        # Legs (thigh + calf)
        thigh_l_v, thigh_l_n = transform_mesh(cyl_v, cyl_n, translate=(-0.20, -0.55, 0.0), scale=1.10)
        thigh_r_v, thigh_r_n = transform_mesh(cyl_v, cyl_n, translate=(0.20, -0.55, 0.0), scale=1.10)
        geoms.append(make_geom(thigh_l_v, thigh_l_n, cyl_i, body_col))
        geoms.append(make_geom(thigh_r_v, thigh_r_n, cyl_i, body_col))

        calf_l_v, calf_l_n = transform_mesh(cyl_v, cyl_n, translate=(-0.20, -0.95, 0.0), scale=0.98)
        calf_r_v, calf_r_n = transform_mesh(cyl_v, cyl_n, translate=(0.20, -0.95, 0.0), scale=0.98)
        geoms.append(make_geom(calf_l_v, calf_l_n, cyl_i, body_col))
        geoms.append(make_geom(calf_r_v, calf_r_n, cyl_i, body_col))

        # Simple "bones" (thin bright cylinders inside legs)
        bone_l_v, bone_l_n = transform_mesh(nerve_v, nerve_n, translate=(-0.20, -0.75, 0.02), scale=1.0)
        bone_r_v, bone_r_n = transform_mesh(nerve_v, nerve_n, translate=(0.20, -0.75, 0.02), scale=1.0)
        geoms.append(make_geom(bone_l_v, bone_l_n, nerve_i, bone_col))
        geoms.append(make_geom(bone_r_v, bone_r_n, nerve_i, bone_col))

        # Organs (inside torso)
        brain_v, brain_n = transform_mesh(sphere_v, sphere_n, translate=(0.0, 0.62, 0.0), scale=0.55)
        geoms.append(make_geom(brain_v, brain_n, sphere_i, col_brain))
        lung_l_v, lung_l_n = transform_mesh(sphere_v, sphere_n, translate=(-0.14, 0.34, 0.10), scale=0.85)
        lung_r_v, lung_r_n = transform_mesh(sphere_v, sphere_n, translate=(0.14, 0.34, 0.10), scale=0.85)
        geoms.append(make_geom(lung_l_v, lung_l_n, sphere_i, col_lung))
        geoms.append(make_geom(lung_r_v, lung_r_n, sphere_i, col_lung))

        pulse = 1.0 + 0.10 * math.sin(2.0 * math.pi * (s.hr / 60.0) * max(0.0, s.t))
        heart_v, heart_n = transform_mesh(sphere_v, sphere_n, translate=(0.06, 0.22, 0.22), scale=0.60 * pulse)
        geoms.append(make_geom(heart_v, heart_n, sphere_i, col_heart))

        liver_v, liver_n = transform_mesh(sphere_v, sphere_n, translate=(0.18, 0.05, 0.18), scale=0.78)
        gut_v, gut_n = transform_mesh(sphere_v, sphere_n, translate=(-0.12, -0.05, 0.22), scale=0.72)
        geoms.append(make_geom(liver_v, liver_n, sphere_i, col_liver))
        geoms.append(make_geom(gut_v, gut_n, sphere_i, col_gut))

        kid_l_v, kid_l_n = transform_mesh(sphere_v, sphere_n, translate=(-0.18, -0.12, 0.00), scale=0.55)
        kid_r_v, kid_r_n = transform_mesh(sphere_v, sphere_n, translate=(0.18, -0.12, 0.00), scale=0.55)
        geoms.append(make_geom(kid_l_v, kid_l_n, sphere_i, col_kidney))
        geoms.append(make_geom(kid_r_v, kid_r_n, sphere_i, col_kidney))

        # Leg nerves (thin colored cylinders, front of bones)
        nerve_l_v, nerve_l_n = transform_mesh(nerve_v, nerve_n, translate=(-0.20, -0.75, 0.05), scale=1.0)
        nerve_r_v, nerve_r_n = transform_mesh(nerve_v, nerve_n, translate=(0.20, -0.75, 0.05), scale=1.0)
        geoms.append(make_geom(nerve_l_v, nerve_l_n, nerve_i, col_nerve))
        geoms.append(make_geom(nerve_r_v, nerve_r_n, nerve_i, col_nerve))

    @window.event
    def on_draw():
        window.clear()
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_CULL_FACE)
        gl.glClearColor(0.08, 0.08, 0.10, 1.0)

        mvp = compute_mvp()
        program["u_mvp"] = mvp
        program["u_light_dir"] = (0.3, -0.9, 0.2)
        batch.draw()

    @window.event
    def on_mouse_drag(x, y, dx, dy, buttons, modifiers):
        nonlocal camera_yaw, camera_pitch
        camera_yaw += dx * 0.008
        camera_pitch += dy * 0.008
        camera_pitch = clamp(camera_pitch, -1.2, 1.2)

    @window.event
    def on_mouse_scroll(x, y, scroll_x, scroll_y):
        nonlocal camera_dist
        camera_dist *= (0.9 ** scroll_y)
        camera_dist = clamp(camera_dist, 1.0, 6.0)

    pyglet.clock.schedule_interval(update_scene, 1.0 / 20.0)
    pyglet.app.run()
    client.stop()


if __name__ == "__main__":
    run()
