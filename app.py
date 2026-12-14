"""Loopback-only web interface. Serve explicit routes, never the project directory."""
import json
import os
import sys
import webbrowser
from urllib.request import urlopen
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gemini
from assistant import ask, ModelUnavailable
from index import PDF, ROOT, collection


QUESTIONS = json.loads((ROOT / "questions.json").read_text())


class Handler(BaseHTTPRequestHandler):
    def send(self, data, mime="application/json"):
        if mime == "application/json":
            data = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get("Host") == host and
                self.headers.get("Origin", "http://" + host) == "http://" + host)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == "/":
            self.send((ROOT / "web.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/manual.pdf":
            self.send(PDF.read_bytes(), "application/pdf")
        elif self.path == "/info":
            self.send(dict(questions=QUESTIONS, count=collection().count(),
                           mode=gemini.mode()))
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path != "/ask" or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 8192:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
            query = data["question"]
            if not isinstance(query, str) or not 0 < len(query.strip()) <= 1000:
                return self.send_error(400)
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        try:
            self.send(ask(query, engine="off" if data.get("local") else None))
        except ModelUnavailable:
            self.send_error(503, "Gemini unavailable")
        except Exception:
            self.send_error(500, "Retrieval failed")


if __name__ == "__main__":
    port = int(os.getenv("X9_PORT", "8765"))
    if "--open" in sys.argv:
        try:
            with urlopen(f"http://127.0.0.1:{port}/info", timeout=2) as existing:
                if json.load(existing)["questions"] == QUESTIONS:
                    webbrowser.open(f"http://127.0.0.1:{port}")
                    sys.exit(0)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    collection()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{httpd.server_port}"
    print(f"Open {url}", flush=True)
    if "--open" in sys.argv:
        webbrowser.open(url)
    httpd.serve_forever()
