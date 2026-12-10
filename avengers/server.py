"""Web HQ: a zero-dependency dashboard that streams a mission live (Server-Sent Events)."""
from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .heroes import LEADER, ROSTER
from .leader import Commander
from .memory import MemoryStore

STATIC = Path(__file__).parent / "static"
MISSIONS: dict[str, dict] = {}  # id -> {"events": [...], "done": bool, "cond": Condition}


def _start(objective: str, mock: bool, model: str | None, effort: str) -> str:
    mid = uuid.uuid4().hex[:10]
    rec = {"events": [], "done": False, "cond": threading.Condition()}
    MISSIONS[mid] = rec

    def on_event(ev: dict) -> None:
        with rec["cond"]:
            rec["events"].append(ev)
            rec["cond"].notify_all()

    def worker() -> None:
        try:
            Commander(mock=mock, model=model, effort=effort, on_event=on_event).run(objective)
        except Exception as exc:
            on_event({"type": "error", "agent": "commander", "text": f"{type(exc).__name__}: {exc}"})
        finally:
            with rec["cond"]:
                rec["done"] = True
                rec["cond"].notify_all()

    threading.Thread(target=worker, daemon=True).start()
    return mid


def make_handler(mock: bool, model: str | None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the console quiet
            pass

        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = (STATIC / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/roster":
                self._json({"leader": LEADER, "heroes": [h.card() for h in ROSTER.values()],
                            "mock": mock})
            elif self.path == "/api/memories":
                self._json(MemoryStore().all())
            elif self.path.startswith("/api/events/"):
                self._stream(self.path.rsplit("/", 1)[-1])
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/api/mission":
                return self._json({"error": "not found"}, 404)
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
            objective = (data.get("objective") or "").strip()
            if not objective:
                return self._json({"error": "objective required"}, 400)
            effort = data.get("effort", "high")
            if effort not in ("low", "medium", "high", "xhigh", "max"):
                effort = "high"
            self._json({"id": _start(objective, mock, model, effort)})

        def _stream(self, mid: str):
            rec = MISSIONS.get(mid)
            if rec is None:
                return self._json({"error": "unknown mission"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            sent = 0
            try:
                while True:
                    with rec["cond"]:
                        while sent >= len(rec["events"]) and not rec["done"]:
                            rec["cond"].wait(timeout=15)
                            if sent >= len(rec["events"]) and not rec["done"]:
                                self.wfile.write(b": keepalive\n\n")
                                self.wfile.flush()
                        batch = rec["events"][sent:]
                        done = rec["done"]
                    for ev in batch:
                        self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
                    sent += len(batch)
                    self.wfile.flush()
                    if done and sent >= len(rec["events"]):
                        self.wfile.write(b"event: end\ndata: {}\n\n")
                        self.wfile.flush()
                        return
            except (BrokenPipeError, ConnectionResetError):
                return

    return Handler


def serve(port: int = 8642, mock: bool = False, model: str | None = None) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(mock, model))
    mode = "MOCK (offline)" if mock else (model or "claude-opus-5-5")
    print(f"⭐ Agent Avengers HQ running at http://127.0.0.1:{port}  [{mode}]  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nHQ offline.")
