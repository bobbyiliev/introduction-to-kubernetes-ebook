"""The notes app: a small web app for the Introduction to Kubernetes eBook.

It keeps notes in PostgreSQL when DATABASE_URL is set, and in memory otherwise.
"""

import json
import os
import signal
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import psycopg

VERSION = os.environ.get("APP_VERSION", "1.0")
GREETING = os.environ.get("GREETING", "Hello")
PORT = int(os.environ.get("PORT", "8080"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
HOSTNAME = socket.gethostname()

memory_notes = []
memory_lock = threading.Lock()


def db():
    return psycopg.connect(DATABASE_URL, connect_timeout=2, autocommit=True)


def init_db():
    with db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS notes (id SERIAL PRIMARY KEY, text TEXT NOT NULL)")


def list_notes():
    if not DATABASE_URL:
        with memory_lock:
            return list(memory_notes)
    init_db()
    with db() as conn:
        rows = conn.execute("SELECT id, text FROM notes ORDER BY id").fetchall()
    return [{"id": r[0], "text": r[1]} for r in rows]


def add_note(text):
    if not DATABASE_URL:
        with memory_lock:
            note = {"id": len(memory_notes) + 1, "text": text}
            memory_notes.append(note)
            return note
    init_db()
    with db() as conn:
        row = conn.execute("INSERT INTO notes (text) VALUES (%s) RETURNING id", (text,)).fetchone()
    return {"id": row[0], "text": text}


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, content_type="text/plain"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, code, value):
        self.send(code, json.dumps(value) + "\n", "application/json")

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.send(200, f"{GREETING} from notes {VERSION} on {HOSTNAME}\n")
        elif url.path == "/healthz":
            self.send(200, "ok\n")
        elif url.path == "/readyz":
            if not DATABASE_URL:
                self.send(200, "ready\n")
                return
            try:
                with db() as conn:
                    conn.execute("SELECT 1")
                self.send(200, "ready\n")
            except psycopg.Error:
                self.send(503, "database not reachable\n")
        elif url.path == "/notes":
            try:
                self.send_json(200, list_notes())
            except psycopg.Error as e:
                self.send_json(500, {"error": str(e).strip()})
        elif url.path == "/work":
            # Burns CPU for the given number of milliseconds, for scaling tests.
            ms = int(parse_qs(url.query).get("ms", ["100"])[0])
            end = time.perf_counter() + ms / 1000
            while time.perf_counter() < end:
                pass
            self.send(200, f"worked {ms} ms on {HOSTNAME}\n")
        else:
            self.send(404, "not found\n")

    def do_POST(self):
        if urlparse(self.path).path != "/notes":
            self.send(404, "not found\n")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            text = json.loads(self.rfile.read(length) or b"{}").get("text", "").strip()
        except (ValueError, AttributeError):
            text = ""
        if not text:
            self.send_json(400, {"error": "text is required"})
            return
        try:
            self.send_json(201, add_note(text))
        except psycopg.Error as e:
            self.send_json(500, {"error": str(e).strip()})

    def log_message(self, format, *args):
        pass

    def log_request(self, code="-", size="-"):
        print(f"{self.command} {self.path} {code}", flush=True)


def main():
    server = ThreadingHTTPServer(("", PORT), Handler)

    # Kubernetes sends SIGTERM before it stops a container.
    def stop(signum, frame):
        print("Received SIGTERM, shutting down", flush=True)
        threading.Thread(target=server.shutdown).start()

    signal.signal(signal.SIGTERM, stop)
    storage = "PostgreSQL" if DATABASE_URL else "memory"
    print(f"notes {VERSION} listening on port {PORT}, storing notes in {storage}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
