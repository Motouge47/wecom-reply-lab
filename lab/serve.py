"""Loopback-only demo. Named synthetic cases and a read-only workbench."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import argparse
import json
from cases import CASES, run_case

WORKBENCH = Path(__file__).resolve().parents[1] / "workbench"
DESK_FILES = {
    "/workbench/": ("index.html", "text/html"),
    "/workbench/index.html": ("index.html", "text/html"),
    "/workbench/style.css": ("style.css", "text/css"),
    "/workbench/data.js": ("data.js", "text/javascript"),
    "/workbench/state.js": ("state.js", "text/javascript"),
    "/workbench/app.js": ("app.js", "text/javascript"),
}
DESK_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; connect-src 'none'; object-src 'none'; "
    "form-action 'none'; base-uri 'none'; frame-src 'none'; frame-ancestors 'none'"
)


class LabHandler(BaseHTTPRequestHandler):
    def send_error(self, code, message=None, explain=None):
        # Keep error responses independent of client-supplied text.
        super().send_error(code)

    def do_GET(self):
        host = self.headers.get("Host", "")
        if host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            return self.send_error(400)
        if self.path in ("/","/index.html"):
            body = Path(__file__).with_name("index.html").read_bytes()
            typ = "text/html"
        elif self.path == "/workbench":
            self.send_response(308)
            self.send_header("Location", "/workbench/")
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        elif self.path in DESK_FILES:
            # The request path is a lookup key, never a filesystem path.
            filename, typ = DESK_FILES[self.path]
            path = WORKBENCH / filename
            try:
                if path.resolve(strict=True) != path or not path.is_file():
                    return self.send_error(404)
                body = path.read_bytes()
            except (OSError, RuntimeError):
                return self.send_error(404)
        elif self.path == "/health":
            body = b'{"mode":"mock-only","wecom_connected":false}'
            typ = "application/json"
        elif self.path.startswith("/simulate/") and self.path[10:] in CASES:
            try:
                body = json.dumps(run_case(self.path[10:]), ensure_ascii=False).encode("utf-8")
            except Exception:
                return self.send_error(500)
            typ = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        if self.path in DESK_FILES:
            self.send_header("Content-Security-Policy", DESK_POLICY)
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self,*args):
        pass


def main():
    p = argparse.ArgumentParser(description="Local synthetic inbox demo")
    p.add_argument("--port",type=int,default=8765)
    args = p.parse_args()
    with HTTPServer(("127.0.0.1",args.port),LabHandler) as srv:
        print(f"LOCAL DEMO ONLY   http://127.0.0.1:{srv.server_port}/   Ctrl+C to stop",flush=True)
        print(f"INBOX PREVIEW     http://127.0.0.1:{srv.server_port}/workbench/", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
