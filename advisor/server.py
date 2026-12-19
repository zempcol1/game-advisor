"""Local web server: serves the UI and a small JSON API. Listens on 127.0.0.1 only."""
from __future__ import annotations

import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import context, galaxy, stats, store
from . import sync as syncer

WEB_DIR = store.ROOT / "web"
MAX_BODY = 1_000_000
_sync_lock = threading.Lock()


def sync(db: str | None = None) -> dict:
    with _sync_lock:
        return syncer.run(db, log=lambda m: print(m, flush=True))


def _payload() -> dict:
    lib = store.load_library()
    notes = store.load_notes()
    return {
        "synced_at": lib["synced_at"],
        "games": lib["games"],
        "notes": notes,
        "statuses": store.STATUSES,
        "stats": stats.compute(lib["games"], notes) if lib["games"] else None,
        "has_profile": store.profile_exists(),
    }


def _settings() -> dict:
    """The saved settings plus what each source looks like right now."""
    from . import steam
    cfg = store.load_settings()
    return {"settings": cfg, "default_db": str(galaxy.DEFAULT_DB), "data_dir": str(store.DATA_DIR),
            "galaxy": galaxy.status(cfg["galaxy_db"] or None), "steam": steam.status(cfg["steam_dir"] or None)}


class Handler(BaseHTTPRequestHandler):
    server_version = "GameAdvisor"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    # Only answer requests addressed to this server, from this server's own pages.
    # Blocks other websites (and DNS rebinding) from reading or changing your data.
    def _allowed(self, write: bool) -> bool:
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in hosts:
            return False
        if write:
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc not in hosts:
                return False
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return False
        return True

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if not self._allowed(write=False):
            return self._send(403, b'{"error":"forbidden"}')
        path = urlparse(self.path).path
        if path == "/api/library":
            return self._json(_payload())
        if path == "/api/profile":
            return self._json({"text": store.load_profile(), "exists": store.profile_exists()})
        if path == "/api/settings":
            return self._json(_settings())
        rel =path.lstrip("/") or "index.html"
        f = (WEB_DIR / rel).resolve()
        if WEB_DIR.resolve() not in f.parents or not f.is_file():
            f = WEB_DIR / "index.html"
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def do_POST(self):
        if not self._allowed(write=True):
            return self._send(403, b'{"error":"forbidden"}')
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/sync":
                report = sync().get("report", [])
                return self._json({**_payload(), "report": report})
            if path == "/api/note":
                games = store.load_library()["games"]
                g = next((x for x in games if x["id"] == body.get("id")), None)
                if not g:
                    return self._json({"error": "unknown game"}, 404)
                hours = body.get("hours")
                note = store.set_note(g["id"], g["title"], body.get("status"), body.get("verdict"),
                                      float(hours) if hours not in (None, "") else None)
                return self._json({"note": note})
            if path == "/api/tags":
                games = store.load_library()["games"]
                g = next((x for x in games if x["id"] == body.get("id")), None)
                if not g:
                    return self._json({"error": "unknown game"}, 404)
                tags = body.get("tags")
                if not isinstance(tags, list) or len(tags) > 40:
                    raise ValueError("tags must be a list of at most 40 words")
                return self._json({"tags": store.set_tags(g["id"], g["title"], [str(t) for t in tags])})
            if path == "/api/profile":
                store.save_profile(str(body.get("text", "")))
                return self._json({"ok": True})
            if path == "/api/settings":
                store.save_settings(body)
                return self._json(_settings())
            if path == "/api/context":
                lib = store.load_library()
                text = context.build(lib["games"], store.load_notes(), store.load_profile(),
                                     str(body.get("question", "")), body.get("scope", "all"))
                return self._json({"text": text})
        except galaxy.GalaxyError as e:
            return self._json({"error": str(e)}, 409)
        except (ValueError, TypeError) as e:
            return self._json({"error": str(e)}, 400)
        self._json({"error": "not found"}, 404)


def serve(port: int = 4871, open_browser: bool = True) -> None:
    url = f"http://127.0.0.1:{port}/"
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        raise SystemExit(f"Cannot listen on {url} ({e}). Is Game Advisor already running? Try --port.")
    print(f"Game Advisor running at {url}  (Ctrl+C to stop)", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        httpd.server_close()
