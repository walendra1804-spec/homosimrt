from __future__ import annotations


class TaichiBackend:
    name = "taichi"

    def __init__(self):
        try:
            import taichi as ti  # type: ignore
        except Exception as e:  # pragma: no cover
            raise RuntimeError(
                "Taichi backend requested but 'taichi' is not installed. Install with: python -m pip install taichi"
            ) from e
        self.ti = ti

