"""The simulated inbox reads a fixed set of files and never accepts messages."""
from contextlib import contextmanager, redirect_stderr
from http.client import HTTPConnection
from io import StringIO
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

import serve

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pack_workbench


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inbox-preview-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "workbench"
        self.source.mkdir()
        self.assets = {
            "index.html": (
                '<!doctype html><html><head><meta charset="utf-8">'
                '<link rel="stylesheet" href="style.css"></head>'
                '<body><main>虚构会话</main><script src="data.js"></script>'
                '<script src="state.js"></script><script src="app.js"></script></body></html>'),
            "style.css": ".note { color: #135; }",
            "data.js": "const demo = '合成样本';\n",
            "state.js": "const state = { name: demo };\n",
            "app.js": "document.title = state.name;\n",
        }
        for name, src in self.assets.items():
            (self.source / name).write_text(src, encoding="utf-8")
        (self.source / "extra.js").write_text("not an asset", encoding="utf-8")
        for module in (serve, pack_workbench):
            swap = patch.object(module, "WORKBENCH", self.source)
            swap.start()
            self.addCleanup(swap.stop)

    @contextmanager
    def server(self):
        with serve.HTTPServer(("127.0.0.1", 0), serve.LabHandler) as server:
            worker = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            worker.start()
            self.port = server.server_port
            try:
                yield
            finally:
                server.shutdown()
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive())

    def fetch(self, path, expected=200, method="GET", host=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, headers={"Host": host} if host else {})
            response = conn.getresponse()
            self.assertEqual(response.status, expected)
            return response.headers, response.read()
        finally:
            conn.close()

    def test_only_desk_assets_and_fixed_redirect(self):
        with self.server():
            headers, body = self.fetch("/workbench", 308)
            self.assertEqual(headers["Location"], "/workbench/")
            self.assertEqual(body, b"")
            for name, value in self.assets.items():
                with self.subTest(name=name):
                    h, body = self.fetch("/workbench/" + name)
                    self.assertEqual(body.decode("utf-8").replace("\r\n", "\n"), value)
                    self.assertEqual(h.get_content_type(), {
                        ".html": "text/html", ".css": "text/css", ".js": "text/javascript"
                    }[Path(name).suffix])
                    self.assertEqual(h["X-Frame-Options"], "DENY")
                    self.assertEqual(h["Cache-Control"], "no-store")
                    policy = h["Content-Security-Policy"]
                    for item in ("connect-src", "base-uri", "form-action", "object-src",
                                 "frame-src", "frame-ancestors"):
                        self.assertIn(item + " 'none'", policy)
                    self.assertIn("script-src 'self';", policy)
            self.assertEqual(self.fetch("/workbench/")[1], self.fetch("/workbench/index.html")[1])

    def test_no_arbitrary_input_or_files(self):
        with self.server():
            for path in ("extra.js", "index.html?query=fictional", "missing.css", "../lab/engine.py"):
                self.fetch("/workbench/" + path, 404)
            self.fetch("/workbench/", 400, host="unrelated.invalid")
            self.fetch("/workbench/", 501, method="POST")
            self.assertEqual(json.loads(self.fetch("/health")[1]),
                             {"mode": "mock-only", "wecom_connected": False})
            (self.source / "data.js").unlink()
            self.fetch("/workbench/data.js", 404)

    def test_pack_is_portable_and_ordered(self):
        page = pack_workbench.build()
        self.assertIn("虚构会话", page)
        self.assertIn("connect-src 'none'", page)
        self.assertNotIn(' src="', page)
        self.assertNotIn(' href="', page)
        self.assertNotIn("not an asset", page)
        previous = 0
        for name in ("style.css", "data.js", "state.js", "app.js"):
            value = self.assets[name]
            index = page.index(value)
            self.assertGreater(index, previous)
            previous = index
            if name.endswith(".js"):
                digest = base64.b64encode(hashlib.sha256(value.encode()).digest()).decode()
                self.assertIn("'sha256-" + digest + "'", page)
                self.assertIn("<script>" + value + "</script>", page)

    def test_pack_requires_intact_slots_and_unambiguous_code(self):
        html = self.source / "index.html"
        original = self.assets["index.html"]
        html.write_text(original.replace("data.js", "other.js"), encoding="utf-8")
        with self.assertRaises(ValueError):
            pack_workbench.build()
        html.write_text(original, encoding="utf-8")
        (self.source / "app.js").write_text("const delimiter = '</script>'", encoding="utf-8")
        with self.assertRaises(ValueError):
            pack_workbench.build()

    def test_cli_never_overwrites_files(self):
        target = self.root / "单文件工作台.html"
        with patch.object(sys, "argv", ["pack_workbench.py", str(target)]):
            pack_workbench.main()
            self.assertEqual(target.read_text(encoding="utf-8"), pack_workbench.build())
            target.write_text("keep", encoding="utf-8")
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as stopped:
                pack_workbench.main()
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
