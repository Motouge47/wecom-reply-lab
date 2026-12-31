"""V18: synthetic data only. All files belong to one temporary test directory."""
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import secrets
import socket
from socketserver import TCPServer
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import engine
import serve


class DataBoundaryTests(unittest.TestCase):
    def setUp(self):
        # Short groups keep the synthetic exercise number eligible for a reply.
        self.marker = "v18-" + "-".join(secrets.token_hex(1) for _ in range(8))
        self.detail = "fictional-" + secrets.token_hex(12)
        self.question = f"视频配套练习表{self.marker}怎么领？"

    def check_clean(self, surface, data):
        # Even a failed test should name the surface without dumping its contents.
        raw = data if isinstance(data, bytes) else str(data).encode("utf-8")
        folded = raw.lower()
        if any(value.encode() in folded for value in (self.marker, self.detail)):
            raise self.failureException(f"Synthetic private text reached {surface}") from None

    @contextmanager
    def capture_output(self):
        stream = StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                yield
            except Exception as exc:
                self.check_clean("uncaught exception", exc)
                raise
            finally:
                self.check_clean("stdout or stderr", stream.getvalue())

    def test_sqlite_receipts_backup_export_and_removal(self):
        with tempfile.TemporaryDirectory(prefix="v18-") as tmp, self.capture_output():
            root = Path(tmp)
            main, backup, export = root / "test.db", root / "copy.db", root / "counts.json"
            inbox = engine.MockChannel()
            statements = []
            with closing(engine.Engine(main)) as db:
                db.con.set_trace_callback(statements.append)
                db.set_online(True)
                results = [
                    db.receive(engine.Event("m1", text=self.question), 0),
                    db.receive(engine.Event("m2", peer="guest-B", text=f"找人核实我的个人信息{self.detail}"), 0),
                    db.dispatch(inbox, 0),
                    db.receive(engine.Event("m3", text=f"请不要再联系我，{self.marker}"), 1),
                    db.dispatch(inbox, 1),
                ]
                self.check_clean("engine output", (results, db.states()))
                self.check_clean("simulated receipts", inbox.receipts)
                self.assertEqual(results, ["pending", "handoff", ["confirmed", "confirmed"], "paused", []])
                self.assertEqual([r[3] for r in inbox.receipts],
                                 ["【自动助手】" + engine.REPLIES["资料怎么领"], engine.HANDOFF])
                self.check_clean("SQLite statements", statements)
                self.check_clean("SQLite dump", "\n".join(db.con.iterdump()))
                with closing(sqlite3.connect(backup)) as copy:
                    db.con.backup(copy)
                    self.assertEqual(copy.execute("PRAGMA quick_check").fetchone(), ("ok",))
                    self.check_clean("backup dump", "\n".join(copy.iterdump()))
                    # This export is a deletion drill, never a dump of individual rows.
                    counts = dict(copy.execute("SELECT status, count(*) FROM msgs GROUP BY status"))
                    export.write_text(json.dumps(counts), encoding="utf-8")

            for item in (main, backup, export):
                self.assertGreater(item.stat().st_size, 0)
            for item in root.iterdir():
                self.check_clean("temporary file", item.read_bytes())
            self.assertEqual(json.loads(export.read_text(encoding="utf-8")), {"confirmed": 2, "paused": 1})
        # TemporaryDirectory owns cleanup, including any SQLite sidecars.
        for item in (main, backup, export, root):
            self.assertFalse(item.exists())

    def test_router_and_channel_errors_do_not_disclose_details(self):
        inbox = engine.MockChannel()
        with self.capture_output(), closing(engine.Engine()) as db:
            db.set_online(True)
            with patch.object(engine, "classify", side_effect=RuntimeError(self.detail)) as route:
                rejected = db.receive(engine.Event("bad", text=self.question), 0)
                route.assert_called_once()
            accepted = db.receive(engine.Event("good", peer="guest-B", text=self.question), 0)
            with patch.object(inbox, "deliver", side_effect=TimeoutError(self.detail)) as send:
                result = db.dispatch(inbox, 0)
                send.assert_called_once()
            self.check_clean("failure output", (rejected, accepted, result, db.states(), inbox.receipts))
            self.check_clean("failure storage", "\n".join(db.con.iterdump()))
            self.assertEqual((rejected, accepted, result), ("malformed", "pending", ["uncertain"]))

    def request(self, line, status, *, host=None, body=""):
        # Bind directly to loopback, without DNS, a proxy, or a background service.
        with self.capture_output(), TCPServer(("127.0.0.1", 0), serve.LabHandler) as server:
            server.server_port = server.server_address[1]
            server.timeout = 3
            host = host or f"127.0.0.1:{server.server_port}"
            payload = body.encode()
            headers = (f"{line}\r\nHost: {host}\r\nX-Test-Trace: {self.detail}\r\n"
                       f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n")
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
                client.settimeout(3)
                client.connect(server.server_address)
                client.sendall(headers.encode("ascii") + payload)
                client.shutdown(socket.SHUT_WR)
                server.handle_request()
                response = b"".join(iter(lambda: client.recv(8192), b""))
            self.check_clean("HTTP status, headers or body", response)
            # A malformed version can yield an error page without an HTTP status line.
            if response.startswith(b"HTTP/"):
                self.assertEqual(response.split(None, 2)[1], str(status).encode())
            else:
                self.assertEqual(status, 400)
                self.assertIn(b"400", response)
            return response.partition(b"\r\n\r\n")[2]

    def test_public_replay_and_http_errors_exclude_request_content(self):
        replay = self.request("GET /simulate/regular HTTP/1.1", 200)
        self.assertEqual(json.loads(replay)["code"], "regular")
        self.request(f"GET /simulate/regular?text={self.marker} HTTP/1.1", 404)
        self.request("GET /health HTTP/1.1", 400, host=self.marker)
        self.request("POST /simulate/regular HTTP/1.1", 501, body=self.question)
        self.request(f"{self.marker} /health HTTP/1.1", 501)
        self.request(f"GET /health HTTP/{self.marker}", 400)

    def test_replay_exception_does_not_escape_to_page_or_logs(self):
        with patch.object(serve, "run_case", side_effect=RuntimeError(self.marker)) as replay:
            self.request("GET /simulate/regular HTTP/1.1", 500)
            replay.assert_called_once_with("regular")


if __name__ == "__main__":
    unittest.main()
