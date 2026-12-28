"""Loopback-only JSON API and static UI. Run python3 server.py --demo."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

import catalog
from demo import seed
from profile_csv import Invalid, require

STATIC = Path(__file__).parent / "static"
PAGES = {
    "/shoal.svg": ("shoal.svg", "image/svg+xml"),
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
WRITES = {"/api/add": catalog.add, "/api/link": catalog.link}


def read(db, route, params):
    def num(name, default=None):
        if name not in params:
            return default
        value = params[name]
        require(value.isdecimal() and len(value) <= 18, "Invalid numeric parameter.")
        return int(value)

    key = num("id")
    if route == "/api/search":
        return catalog.search(
            db, params.get("q", ""), num("offset", 0), num("limit", 50)
        )
    if route == "/api/dataset":
        return catalog.detail(db, key, num("rev"))
    if route == "/api/diff":
        return catalog.diff(db, key, num("from"), num("to"))
    if route == "/api/similar":
        return catalog.similar(db, key, num("rev"), num("column"))
    if route == "/api/export":
        return catalog.export(db)
    raise Invalid("Unknown endpoint.")


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON field.")
    return obj


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        pass  # Don't log search terms.

    def reply(self, status, body, mime="application/json", download=False):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        if download:
            self.send_header(
                "Content-Disposition", 'attachment; filename="shoal-catalog.json"'
            )
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        host = self.headers.get("Host")
        allowed = {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
        if (
            host not in allowed
            or self.headers.get("Origin", "http://" + host) != "http://" + host
        ):
            return self.reply(403, encode({"error": "Local requests only."}))
        route = urlsplit(self.path)
        post = self.command == "POST"
        if not post and route.path in PAGES:
            name, mime = PAGES[route.path]
            return self.reply(200, (STATIC / name).read_bytes(), mime)
        if not route.path.startswith("/api/"):
            return self.reply(404, b'{"error":"Not found."}')
        with closing(catalog.connect(self.server.path)) as db:
            if post:
                require(
                    self.headers.get_content_type() == "application/json",
                    "Use application/json.",
                )
                require(
                    not self.headers.get_all("Transfer-Encoding")
                    and len(self.headers.get_all("Content-Length", [])) == 1,
                    "Send a single Content-Length.",
                )
                length = int(self.headers.get("Content-Length", "-1"))
                require(
                    0 < length <= catalog.MAX_TRANSFER, "Body must be 1 byte to 32 MiB."
                )
                buf = self.rfile.read(length)
                require(len(buf) == length, "Incomplete upload.")
                payload = json.loads(buf.decode(), object_pairs_hook=unique_fields)
                require(type(payload) is dict)
                if route.path == "/api/import":
                    result = catalog.restore(db, payload)
                else:
                    require(route.path in WRITES, "Unknown endpoint.")
                    result = WRITES[route.path](db, **payload)
            else:
                db.execute("BEGIN")
                params = {
                    k: v[0] for k, v in parse_qs(route.query, max_num_fields=10).items()
                }
                result = read(db, route.path, params)
            self.reply(200, encode(result), download=route.path == "/api/export")

    def do_GET(self):
        try:
            with self.server.slots:
                self.dispatch()
        except Invalid as e:
            self.reply(400, encode({"error": str(e)}))
        except (TypeError, ValueError, RecursionError, OverflowError):
            self.reply(
                400,
                encode({"error": "Invalid request. Check fields and UTF-8 encoding."}),
            )
        except sqlite3.Error:
            self.reply(
                503, encode({"error": "Storage unavailable. Check the local database."})
            )
        except (TimeoutError, ConnectionError):
            return

    do_POST = do_GET


def serve(path, port=8765, demo=False):
    with closing(catalog.connect(path)) as db:
        catalog.init(db)
        if demo and not catalog.search(db)["total"]:
            seed(db)
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.path = path
    http.slots = BoundedSemaphore(4)
    return http


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Shoal • local dataset catalog")
    parser.add_argument("--db", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--demo", action="store_true", help="seed a separate database if empty"
    )
    options = parser.parse_args()
    os.umask(0o077)
    path = options.db or Path.home() / ".shoal" / (
        "demo.sqlite" if options.demo else "catalog.sqlite"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with serve(path, options.port, options.demo) as server:
        print(f"Shoal • http://127.0.0.1:{server.server_port} • {path}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
