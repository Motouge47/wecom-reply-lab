"""Local test service. Only named synthetic cases. No customer data intake."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import argparse
import json
from cases import CASES, run_case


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
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
