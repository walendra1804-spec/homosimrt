from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TelemetryConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    hz: float = 20.0


class TelemetryServer:
    def __init__(self, *, config: TelemetryConfig, get_payload):
        self._config = config
        self._get_payload = get_payload
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._server_sock: socket.socket | None = None

    @property
    def port(self) -> int:
        return int(self._config.port)

    def start(self) -> bool:
        if self._thread is not None:
            return True
        self._stop.clear()
        cfg = self._config
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock = server
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((cfg.host, int(cfg.port)))
            server.listen(5)
            server.settimeout(0.2)
        except OSError:
            try:
                server.close()
            except Exception:
                pass
            self._server_sock = None
            return False
        self._thread = threading.Thread(target=self._run, name="telemetry", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        sock = self._server_sock
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._thread = None

    def _run(self) -> None:
        cfg = self._config
        server = self._server_sock
        if server is None:
            return

        clients: list[socket.socket] = []
        last_send = 0.0
        period = 1.0 / max(1e-6, float(cfg.hz))

        try:
            while not self._stop.is_set():
                try:
                    client, _addr = server.accept()
                    client.setblocking(False)
                    clients.append(client)
                except TimeoutError:
                    pass
                except OSError:
                    # closed
                    break

                now = time.perf_counter()
                if now - last_send < period:
                    time.sleep(0.001)
                    continue
                last_send = now

                payload = self._get_payload()
                if payload is None:
                    continue
                line = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")

                alive: list[socket.socket] = []
                for c in clients:
                    try:
                        c.send(line)
                        alive.append(c)
                    except (BlockingIOError, InterruptedError):
                        alive.append(c)
                    except OSError:
                        try:
                            c.close()
                        except Exception:
                            pass
                clients = alive
        finally:
            for c in clients:
                try:
                    c.close()
                except Exception:
                    pass
            try:
                server.close()
            except Exception:
                pass
