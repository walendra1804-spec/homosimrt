from __future__ import annotations

import subprocess
import sys
import threading
import time


def _require_dearpygui():
    try:
        import dearpygui.dearpygui as dpg  # type: ignore
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "Missing GUI dependency 'dearpygui'. Install with: python -m pip install -r homosimrt/requirements.txt"
        ) from e
    return dpg


def run_gui(*, profile, scenario) -> None:
    dpg = _require_dearpygui()

    from homosimrt.engine.core.runner import SimulationRunner

    runner = SimulationRunner(profile=profile, scenario=scenario)
    runner.start()

    plot_window_seconds = 30.0
    plot_max_points = 2000

    def lerp(a: float, b: float, t: float) -> float:
        return a + (b - a) * t

    def nerve_color(severity_0_1: float) -> list[int]:
        t = max(0.0, min(1.0, float(severity_0_1)))
        r = int(lerp(40, 220, t))
        g = int(lerp(200, 60, t))
        b = int(lerp(60, 60, t))
        return [r, g, b, 255]

    def status_color(value: float, *, good_low: float, good_high: float, bad_low: float, bad_high: float) -> list[int]:
        v = float(value)
        if good_low <= v <= good_high:
            return [60, 200, 100, 255]
        if v <= bad_low or v >= bad_high:
            return [220, 70, 70, 255]

        if v < good_low:
            t = (good_low - v) / max(1e-9, good_low - bad_low)
        else:
            t = (v - good_high) / max(1e-9, bad_high - good_high)
        t = max(0.0, min(1.0, t))

        # yellow -> red as it gets worse
        r = int(lerp(220, 220, t))
        g = int(lerp(200, 70, t))
        b = int(lerp(80, 70, t))
        return [r, g, b, 255]

    ui_state = {
        "running": True,
        "speed": 1.0,
        "activity_mode": "walk",
        "activity_intensity": 0.35,
        "neuropathy": float(profile.neuropathy_severity),
    }

    def on_close():
        ui_state["running"] = False
        runner.stop()
        dpg.stop_dearpygui()

    def set_speed(sender, app_data):
        ui_state["speed"] = float(app_data)
        runner.set_speed(ui_state["speed"])

    def set_activity_mode(sender, app_data):
        ui_state["activity_mode"] = str(app_data)
        runner.set_activity(mode=ui_state["activity_mode"], intensity=ui_state["activity_intensity"])

    def set_activity_intensity(sender, app_data):
        ui_state["activity_intensity"] = float(app_data)
        runner.set_activity(mode=ui_state["activity_mode"], intensity=ui_state["activity_intensity"])

    def set_neuropathy(sender, app_data):
        ui_state["neuropathy"] = float(app_data)
        runner.set_neuropathy(ui_state["neuropathy"])

    dpg.create_context()
    dpg.create_viewport(title="HomoSimRT (v1)", width=1240, height=760)

    with dpg.handler_registry():
        dpg.add_key_press_handler(key=dpg.mvKey_Escape, callback=lambda: on_close())

    with dpg.window(tag="Primary Window", on_close=lambda: on_close()):
        with dpg.group(horizontal=True):
            dpg.add_button(label="Pause/Resume", callback=lambda: runner.toggle_pause())
            dpg.add_button(label="Reset", callback=lambda: runner.reset())
            dpg.add_slider_float(label="Speed", min_value=0.25, max_value=2.0, default_value=1.0, callback=set_speed)
            viewer_status = dpg.add_text("3D: not started")

            def open_3d_viewer():
                port = runner.telemetry_port()
                if port is None:
                    dpg.set_value(viewer_status, "3D: telemetry disabled")
                    return
                try:
                    # Prefer a realistic model if available (user-supplied .glb).
                    from pathlib import Path

                    candidates = [
                        Path("homosimrt") / "assets" / "human.glb",
                        Path("homosimrt") / "assets" / "ai_girl.glb",
                        Path("ai_girl.glb"),
                    ]
                    model = next((p for p in candidates if p.is_file()), None)

                    if model is not None:
                        cmd = [
                            sys.executable,
                            "-m",
                            "homosimrt.viewer3d_panda",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(port),
                            "--model",
                            str(model),
                            "--fast",
                        ]
                    else:
                        cmd = [sys.executable, "-m", "homosimrt.viewer3d", "--host", "127.0.0.1", "--port", str(port)]
                    subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        close_fds=True,
                    )
                    dpg.set_value(viewer_status, f"3D: running on port {port}")
                except Exception as e:
                    dpg.set_value(viewer_status, f"3D: failed ({type(e).__name__})")

            dpg.add_button(label="Open 3D Viewer", callback=lambda: open_3d_viewer())

        dpg.add_separator()

        with dpg.group(horizontal=True):
            with dpg.child_window(width=380, height=-1):
                dpg.add_text("Vitals")
                vitals_tags = {}
                for key in ("HR", "MAP", "SpO2", "RR", "T_core", "Glucose", "UrineFlow"):
                    vitals_tags[key] = dpg.add_text(f"{key}: -")

                dpg.add_separator()
                dpg.add_text("Leg Nerve & Reflex")
                dpg.add_slider_float(
                    label="Neuropathy severity",
                    min_value=0.0,
                    max_value=1.0,
                    default_value=float(profile.neuropathy_severity),
                    callback=set_neuropathy,
                )
                leg_tags = {}
                for key in ("CV_motor_leg", "CV_sensory_leg", "ReflexGain_ankle", "SensoryLoss_leg", "LegWorkRate"):
                    leg_tags[key] = dpg.add_text(f"{key}: -")

                dpg.add_separator()
                dpg.add_text("Activity")
                dpg.add_combo(
                    label="Mode",
                    items=["rest", "walk", "run"],
                    default_value="walk",
                    callback=set_activity_mode,
                )
                dpg.add_slider_float(
                    label="Intensity",
                    min_value=0.0,
                    max_value=1.0,
                    default_value=0.35,
                    callback=set_activity_intensity,
                )

                dpg.add_separator()
                dpg.add_text("Debug")
                debug_tag = dpg.add_text("-")

            with dpg.child_window(width=-1, height=-1):
                dpg.add_text("Signals (last 30s)")
                dpg.add_text("Human (schematic)")
                with dpg.child_window(height=240, width=-1):
                    # Use a fixed initial size; DearPyGui may treat (-1, -1) as 0 in some layouts.
                    dpg.add_drawlist(width=520, height=220, tag="human_draw")

                with dpg.plot(label="Vitals plot", height=320, width=-1):
                    dpg.add_plot_legend()
                    dpg.add_plot_axis(dpg.mvXAxis, label="t (s)", tag="x_axis_v")
                    dpg.add_plot_axis(dpg.mvYAxis, label="value", tag="y_axis_v")
                    series = {
                        "HR": dpg.add_line_series([], [], label="HR", parent="y_axis_v"),
                        "MAP": dpg.add_line_series([], [], label="MAP", parent="y_axis_v"),
                        "SpO2": dpg.add_line_series([], [], label="SpO2", parent="y_axis_v"),
                        "RR": dpg.add_line_series([], [], label="RR", parent="y_axis_v"),
                        "Glucose": dpg.add_line_series([], [], label="Glucose", parent="y_axis_v"),
                    }

                with dpg.plot(label="Leg plot", height=320, width=-1):
                    dpg.add_plot_legend()
                    dpg.add_plot_axis(dpg.mvXAxis, label="t (s)", tag="x_axis_l")
                    dpg.add_plot_axis(dpg.mvYAxis, label="value", tag="y_axis_l")
                    series_leg = {
                        "CV_motor_leg": dpg.add_line_series([], [], label="CV_motor", parent="y_axis_l"),
                        "ReflexGain_ankle": dpg.add_line_series([], [], label="ReflexGain", parent="y_axis_l"),
                        "LegWorkRate": dpg.add_line_series([], [], label="WorkRate", parent="y_axis_l"),
                    }

    dpg.set_primary_window("Primary Window", True)
    dpg.setup_dearpygui()
    dpg.show_viewport()

    def draw_human(*, s, severity: float, cv_motor: float, cv_sensory: float) -> None:
        draw = "human_draw"
        if not dpg.does_item_exist(draw):
            return
        dpg.delete_item(draw, children_only=True)

        rect = dpg.get_item_rect_size(draw)
        canvas_w = float(rect[0] or 520)
        canvas_h = float(rect[1] or 220)

        base_w, base_h = 260.0, 220.0
        scale = min(canvas_w / base_w, canvas_h / base_h)
        ox = (canvas_w - base_w * scale) * 0.5
        oy = (canvas_h - base_h * scale) * 0.5

        def pt(x: float, y: float) -> tuple[float, float]:
            return (ox + x * scale, oy + y * scale)

        def thick(px: float) -> float:
            return max(1.0, px * scale)

        def ellipse_bounds(center: tuple[float, float], rx: float, ry: float) -> tuple[tuple[float, float], tuple[float, float]]:
            cx, cy = center
            return ((cx - rx, cy - ry), (cx + rx, cy + ry))

        # Canvas coordinates (base): x in [0, 260], y in [0, 220]
        col_brain = status_color(s.sao2, good_low=0.95, good_high=1.0, bad_low=0.82, bad_high=1.0)
        col_lung = status_color(s.sao2, good_low=0.95, good_high=1.0, bad_low=0.82, bad_high=1.0)
        col_heart = status_color(s.hr_bpm, good_low=55.0, good_high=120.0, bad_low=35.0, bad_high=180.0)
        col_kidney = status_color(s.urine_ml_min, good_low=0.5, good_high=3.0, bad_low=0.0, bad_high=8.0)
        col_liver = status_color(s.glucose_mgdl, good_low=75.0, good_high=120.0, bad_low=45.0, bad_high=250.0)
        col_gut = [80, 140, 230, 255] if s.gut_carbs_g > 1.0 else [80, 80, 80, 255]

        outline = [220, 220, 220, 255]
        fill_body = [40, 40, 40, 255]

        # Head / torso
        dpg.draw_circle(pt(60, 35), 18 * scale, color=outline, fill=fill_body, parent=draw)
        dpg.draw_line(pt(60, 55), pt(60, 145), color=[220, 220, 220, 255], thickness=thick(4), parent=draw)
        dpg.draw_line(pt(25, 80), pt(95, 80), color=[220, 220, 220, 255], thickness=thick(4), parent=draw)

        # Organs (schematic, inside torso/head)
        dpg.draw_circle(pt(60, 35), 10 * scale, color=outline, fill=col_brain, parent=draw)  # brain
        pmin, pmax = ellipse_bounds(pt(48, 90), 12 * scale, 16 * scale)
        dpg.draw_ellipse(pmin, pmax, color=outline, fill=col_lung, parent=draw)  # left lung
        pmin, pmax = ellipse_bounds(pt(72, 90), 12 * scale, 16 * scale)
        dpg.draw_ellipse(pmin, pmax, color=outline, fill=col_lung, parent=draw)  # right lung
        dpg.draw_circle(pt(60, 102), 8 * scale, color=outline, fill=col_heart, parent=draw)  # heart
        dpg.draw_rectangle(pt(38, 115), pt(82, 140), color=outline, fill=col_liver, parent=draw)  # liver-ish
        dpg.draw_rectangle(pt(38, 142), pt(62, 160), color=outline, fill=col_gut, parent=draw)  # stomach/gut
        dpg.draw_circle(pt(45, 155), 6 * scale, color=outline, fill=col_kidney, parent=draw)  # left kidney
        dpg.draw_circle(pt(75, 155), 6 * scale, color=outline, fill=col_kidney, parent=draw)  # right kidney

        # Arms
        dpg.draw_line(pt(25, 80), pt(10, 120), color=[160, 160, 160, 255], thickness=thick(3), parent=draw)
        dpg.draw_line(pt(95, 80), pt(110, 120), color=[160, 160, 160, 255], thickness=thick(3), parent=draw)

        # Legs (skeletal)
        dpg.draw_line(pt(60, 145), pt(40, 210), color=[200, 200, 200, 255], thickness=thick(4), parent=draw)
        dpg.draw_line(pt(60, 145), pt(80, 210), color=[200, 200, 200, 255], thickness=thick(4), parent=draw)

        # Leg nerves (highlighted)
        col = nerve_color(severity)
        dpg.draw_line(pt(60, 95), pt(60, 145), color=col, thickness=thick(2), parent=draw)
        dpg.draw_line(pt(58, 145), pt(40, 210), color=col, thickness=thick(3), parent=draw)
        dpg.draw_line(pt(62, 145), pt(80, 210), color=col, thickness=thick(3), parent=draw)
        dpg.draw_circle(pt(40, 210), 4 * scale, color=col, fill=col, parent=draw)
        dpg.draw_circle(pt(80, 210), 4 * scale, color=col, fill=col, parent=draw)

        # Legend / readout
        dpg.draw_text(pt(140, 25), "Leg PNS", color=[220, 220, 220, 255], size=int(14 * scale), parent=draw)
        dpg.draw_text(pt(140, 50), f"Neuropathy: {severity:0.2f}", color=col, size=int(12 * scale), parent=draw)
        dpg.draw_text(pt(140, 70), f"CV motor: {cv_motor:0.1f} m/s", color=[220, 220, 220, 255], size=int(12 * scale), parent=draw)
        dpg.draw_text(pt(140, 90), f"CV sensory: {cv_sensory:0.1f} m/s", color=[220, 220, 220, 255], size=int(12 * scale), parent=draw)

        dpg.draw_text(pt(140, 120), "Organs", color=[220, 220, 220, 255], size=int(14 * scale), parent=draw)
        dpg.draw_text(pt(140, 145), f"SpO2: {100.0*s.sao2:0.1f}%", color=col_lung, size=int(12 * scale), parent=draw)
        dpg.draw_text(pt(140, 165), f"HR: {s.hr_bpm:0.1f} bpm", color=col_heart, size=int(12 * scale), parent=draw)
        dpg.draw_text(pt(140, 185), f"Urine: {s.urine_ml_min:0.2f} mL/min", color=col_kidney, size=int(12 * scale), parent=draw)

    def ui_update_loop():
        while dpg.is_dearpygui_running() and ui_state["running"]:
            snap = runner.get_snapshot()
            if snap is None:
                time.sleep(0.05)
                continue

            s = snap.state
            vitals = {
                "HR": f"{s.hr_bpm:6.1f} bpm",
                "MAP": f"{s.map_mmhg:6.1f} mmHg",
                "SpO2": f"{100.0*s.sao2:6.1f} %",
                "RR": f"{s.rr_bpm:6.1f} /min",
                "T_core": f"{s.t_core_c:6.2f} °C",
                "Glucose": f"{s.glucose_mgdl:6.1f} mg/dL",
                "UrineFlow": f"{s.urine_ml_min:6.1f} mL/min",
            }
            for key, text in vitals.items():
                dpg.set_value(vitals_tags[key], f"{key}: {text}")

            leg = {
                "CV_motor_leg": f"{s.cv_motor_leg_ms:6.2f} m/s",
                "CV_sensory_leg": f"{s.cv_sensory_leg_ms:6.2f} m/s",
                "ReflexGain_ankle": f"{s.reflex_gain_ankle:6.2f}",
                "SensoryLoss_leg": f"{s.sensory_loss_leg:6.2f}",
                "LegWorkRate": f"{s.leg_work_w:6.1f} W",
            }
            for key, text in leg.items():
                dpg.set_value(leg_tags[key], f"{key}: {text}")

            dpg.set_value(debug_tag, f"t={snap.t_sim_s:8.2f}s  paused={snap.paused}  speed={snap.speed:0.2f}")

            draw_human(
                s=s,
                severity=s.sensory_loss_leg,
                cv_motor=s.cv_motor_leg_ms,
                cv_sensory=s.cv_sensory_leg_ms,
            )

            window = runner.get_window(last_seconds=plot_window_seconds, max_points=plot_max_points)
            if window is not None:
                xs = window["t"]
                for name in series:
                    dpg.set_value(series[name], [xs, window[name]])
                for name in series_leg:
                    dpg.set_value(series_leg[name], [xs, window[name]])

            time.sleep(0.05)

    ui_thread = threading.Thread(target=ui_update_loop, name="ui-update", daemon=True)
    ui_thread.start()

    dpg.start_dearpygui()
    on_close()
    dpg.destroy_context()
