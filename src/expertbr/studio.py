"""Loopback-only Studio API and local scan scheduler."""

import json
import mimetypes
import os
import secrets
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .analytics import History, public_from_import, scan_project
from .models import PRESETS, json_bytes, normalize, read_json, write_json
from .publish import REVEAL_NOTE, WEB_FILES, card_text, preview, publish
from .render import png, render_badge, render_card
from .sources import SourceError


class Studio:
    def __init__(self, path, state):
        self.path = path
        self.state = Path(state)
        self.history = History(self.state / "history.sqlite3")
        self.session = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.activity = {"running": False}
        self.closed = threading.Event()

    def config(self):
        return normalize(read_json(self.path, {}))

    def snapshot(self):
        config = self.config()
        records = self.history.records()
        return {"config": config, "view": self.history.private_view(config),
                "public": preview(config, records), "statuses": self.history.statuses(),
                "activity": self.activity, "catalog": PRESETS}

    def start(self, ids=None, refs=(), release=""):
        config = self.config()
        selected = [p for p in config["projects"] if ids is None or p["id"] in ids]
        if not selected or ids is not None and len(selected) != len(set(ids)):
            raise ValueError("Select configured projects to scan")
        if not self.lock.acquire(blocking=False):
            raise ValueError("A scan is already running")
        self.activity = {"running": True, "files": 0, "project": 0, "count": len(selected)}

        def work():
            failed = 0
            try:
                for index, project in enumerate(selected, 1):
                    def progress(files):
                        self.activity = {"running": True, "files": files, "project": index, "count": len(selected)}

                    for ref in refs or [None]:
                        try:
                            progress(0)
                            scan_project(project, self.history, directory=self.path.parent, progress=progress,
                                         token=os.environ.get("EXPERTBR_READ_TOKEN"), historical_ref=ref, label=release)
                        except (OSError, SourceError, ValueError):
                            failed += 1
                if not refs:
                    self.history.mark_portfolio(config)
            finally:
                self.activity = {"running": False, "failures": failed}
                self.lock.release()

        threading.Thread(target=work, daemon=True).start()

    def schedule(self):
        while not self.closed.wait(15):
            try:
                statuses = self.history.statuses()
                due = [project["id"] for project in self.config()["projects"] if project["interval_minutes"] and (
                    project["id"] not in statuses or time.time() - datetime.fromisoformat(
                        statuses[project["id"]]["attempted"]).timestamp() >= project["interval_minutes"] * 60)]
                if due and not self.lock.locked():
                    self.start(due)
            except (OSError, ValueError):
                continue


def serve(config, state, port, open_browser):
    studio = Studio(config, state)
    assets = Path(__file__).with_name("web")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format, *_args):
            pass

        def send_data(self, code, payload, mime="application/json; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' blob: data:; connect-src 'self' https://api.github.com; "
                             "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def json(self, data, code=200):
            self.send_data(code, json_bytes(data))

        def request_path(self):
            expected = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != expected:
                return None
            return urlsplit(self.path).path

        def authorized(self):
            return secrets.compare_digest(self.headers.get("X-ExpertBr-Session", ""), studio.session)

        def do_GET(self):
            path = self.request_path()
            if path is None:
                self.json({"error": "Only the Studio loopback address is accepted."}, 403)
                return
            if path == "/api/state":
                if self.authorized():
                    try:
                        self.json(studio.snapshot())
                    except (OSError, ValueError, TypeError, KeyError):
                        self.json({"error": "Private configuration or history could not be read."}, 422)
                else:
                    self.json({"error": "Invalid Studio session."}, 403)
                return
            name = path.removeprefix("/") or "index.html"
            if name in WEB_FILES:
                content = (assets / name).read_bytes()
                if name == "index.html":
                    content = content.replace(b"EXPERTBR_LOCAL_SESSION", studio.session.encode("ascii"))
                self.send_data(200, content, mimetypes.guess_type(name)[0] or "application/octet-stream")
            elif name in ("expertbr.yml", "expertbr-local.yml"):
                self.send_data(200, (Path(__file__).with_name("templates") / name).read_bytes(), "text/yaml")
            else:
                self.json({"error": "File not available."}, 404)

        def do_POST(self):
            path = self.request_path()
            if path is None or not self.authorized():
                self.json({"error": "Invalid Studio session."}, 403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 3_000_000 or self.headers.get_content_type() != "application/json":
                    self.json({"error": "Expected a JSON request smaller than 3 MB."}, 400)
                    return
                data = json.loads(self.rfile.read(size))
                if path == "/api/config":
                    with studio.lock:
                        config = normalize(data)
                        write_json(studio.path, config)
                        studio.history.mark_portfolio(config)
                    self.json(studio.snapshot())
                elif path == "/api/scan":
                    studio.start(data.get("ids"), data.get("refs", []), str(data.get("release", "")))
                    self.json({"started": True}, 202)
                elif path == "/api/render":
                    if data.get("input"):
                        view = public_from_import(data["input"])
                    elif data.get("audience") == "public":
                        view = preview(studio.config(), studio.history.records())
                    else:
                        view = studio.history.private_view(studio.config())
                    if data.get("locale") in ("en", "ru"):
                        view["locale"] = data["locale"]
                    settings = data.get("preset", {})
                    if "badge" in data:
                        svg = render_badge(view, data["badge"], data.get("style", "aurora"),
                                           project=data.get("project"), days=data.get("days"))
                    else:
                        svg = render_card(view, data.get("type", "overview"), settings)
                    wants_png = data.get("format") == "png"
                    self.send_data(200, png(svg) if wants_png else svg.encode(),
                                   "image/png" if wants_png else "image/svg+xml; charset=utf-8")
                elif path == "/api/publish":
                    with studio.lock:
                        current = studio.config()
                        records = studio.history.records()
                        report = preview(current, records, verify_links=True)
                        text = card_text(current)
                        if data.get("approve") is True:
                            if report != data.get("preview") or text != data.get("card_text"):
                                self.json({"error": "Measurements or permissions changed. Review the latest preview."}, 409)
                                return
                            publish(current, records, studio.state / "public", site=True, verify_links=False, view=report)
                    self.json({"data": report, "card_text": text, "disclosure": REVEAL_NOTE, "written": data.get("approve") is True})
                else:
                    self.json({"error": "Operation unavailable."}, 404)
            except ValueError as error:
                message = str(error) if path == "/api/scan" and not isinstance(error, json.JSONDecodeError) else (
                    "Invalid data. Check required fields, source, public name and update interval.")
                self.json({"error": message}, 422)
            except (KeyError, OSError, TypeError, RuntimeError):
                self.json({"error": "Could not complete the request. Check configuration and local file access."}, 422)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        address = f"http://127.0.0.1:{server.server_port}/"
        print(f"ExpertBr Studio {address}", flush=True)
        threading.Thread(target=studio.schedule, daemon=True).start()
        if open_browser:
            webbrowser.open(address)
        try:
            server.serve_forever()
        finally:
            studio.closed.set()
