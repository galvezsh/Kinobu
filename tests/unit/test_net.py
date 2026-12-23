"""Downloads with the real curl, from a small server of the test's own (HTTPS, with a certificate made for it)."""

import hashlib
import http.server
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from kinobu.errors import E_CHECKSUM, E_DOWNLOAD, KinobuError
from kinobu.system import net
from kinobu.system.files import Files
from kinobu.system.net import Net, sha256_of
from kinobu.system.proc import Proc
from kinobu.ui.term import Ui

BODY = bytes(range(256)) * 400
SHA = hashlib.sha256(BODY).hexdigest()


class Site(http.server.BaseHTTPRequestHandler):
    """/file (it can go on from where it was), /whole (it cannot), /json, /plain (to a site without HTTPS), anything else 404. The
    first time, /cut hangs up in the middle and /reset before it says anything; /busy answers 503 twice, and says to wait an hour."""

    asked: list[tuple[str, str]] = []

    def do_GET(self):  # noqa: N802 - the server's own name
        """Each one, written down with the part it was asked for."""
        part = self.headers.get("Range", "")
        self.asked.append((self.path, part))
        if self.path == "/plain":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_port}/file")
            self.end_headers()
            return
        turn = [path for path, _part in self.asked].count(self.path)
        if self.path == "/busy" and turn < 3 or self.path == "/off":
            self.send_response(503)
            self.send_header("Retry-After", "3600")
            self.end_headers()
            return
        if self.path == "/reset" and turn == 1:
            self.connection.close()
            return
        body = {"/json": b'{"a": 1}', "/page": b"<html>", "/none": None}.get(self.path, BODY)
        since = int(part.removeprefix("bytes=").rstrip("-")) if part and self.path != "/whole" else 0
        if body is None or since >= len(body):
            self.send_error(404 if body is None else 416)
            return
        self.send_response(206 if since else 200)
        if since:
            self.send_header("Content-Range", f"bytes {since}-{len(body) - 1}/{len(body)}")
        self.send_header("Content-Length", str(len(body) - since))
        self.end_headers()
        self.wfile.write(body[since:since + 1000] if self.path == "/cut" and turn < 3 else body[since:])

    def log_message(self, *_args):
        """In silence."""


@unittest.skipUnless(shutil.which("curl") and shutil.which("openssl"), "curl and openssl")
class TestDownloads(unittest.TestCase):
    """What arrives, whole or not at all."""

    @classmethod
    def setUpClass(cls):
        """The site, on a port of its own of this computer."""
        cls.folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.folder)
        cert, key = cls.folder / "cert.pem", cls.folder / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "2",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost", "-keyout", key, "-out", cert],
                       check=True, capture_output=True)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.handle_error = lambda *_: None              # who does not trust it hangs up
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url, cls.cert = f"https://localhost:{server.server_port}", cert

    def setUp(self):
        """A Net over the real curl, which trusts the test's certificate and has a home of its own."""
        self.home = Path(tempfile.mkdtemp(dir=self.folder))
        env = {"CURL_CA_BUNDLE": str(self.cert), "HOME": str(self.home), "CURL_HOME": str(self.home), "no_proxy": "localhost"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.dest, self.part = self.home / "it", self.home / "it.part"
        self.ui = Ui(out=open(os.devnull, "w"), tty=False)
        self.addCleanup(self.ui.out.close)
        self.slept: list[int] = []
        self.net = Net(proc := Proc(self.ui), Files(proc), sleep=self.slept.append)
        Site.asked.clear()

    def refused(self, code: str, path: str, **how) -> None:
        """It ends with that error, and nothing takes the file's name."""
        with self.assertRaises(KinobuError) as e:
            self.net.download(self.url + path, self.dest, **how)
        self.assertEqual(e.exception.code, code)
        self.assertFalse(self.dest.exists())

    def test_whole(self):
        """With its checksum, or without one; on the disk before it takes its name."""
        with mock.patch.object(net.os, "fsync", side_effect=lambda _fd: self.assertFalse(self.dest.exists())) as fsync:
            self.net.download(self.url + "/file", self.dest, sha256=SHA.upper())
        self.assertEqual((sha256_of(self.dest), self.part.exists(), fsync.call_count), (SHA, False, 1))
        self.net.download(self.url + "/whole", self.dest)
        self.assertEqual(self.dest.read_bytes(), BODY)

    def test_not_that_one(self):
        """Another content than the one that was read, a page that is not there, a site that is not who it says."""
        self.refused(E_CHECKSUM, "/file", sha256="0" * 64)
        self.assertFalse(self.part.exists())
        self.refused(E_DOWNLOAD, "/none")
        with mock.patch.dict(os.environ):
            del os.environ["CURL_CA_BUNDLE"]
            (self.home / ".curlrc").write_text("insecure\n")
            self.refused(E_DOWNLOAD, "/file")

    def test_never_without_https(self):
        """Not even when the site itself sends there."""
        self.refused(E_DOWNLOAD, "/plain")
        self.assertEqual(Site.asked, [("/plain", "")])

    def test_it_is_there(self):
        """One that arrived whole in a run that was cut later is not asked for again; another thing with its name is."""
        for had, asked in ((BODY, 0), (b"another", 1)):
            Site.asked.clear()
            self.dest.write_bytes(had)
            self.assertEqual(self.net.download(self.url + "/file", self.dest, sha256=SHA.upper(), resume=True), SHA)
            self.assertEqual((sha256_of(self.dest), len(Site.asked)), (SHA, asked))

    def test_it_goes_on(self):
        """A cut download, from where it was; from the beginning when the site cannot, or when it had arrived whole."""
        for path, had, asked in (("/file", BODY[:1000], ["bytes=1000-"]), ("/whole", BODY[:1000], ["bytes=1000-", ""]),
                                 ("/file", BODY, [f"bytes={len(BODY)}-"]), ("/file", None, [""])):
            with self.subTest(path, had=had and len(had)):
                Site.asked.clear()
                self.dest.unlink(missing_ok=True)
                if had is not None:
                    self.part.write_bytes(had)
                self.net.download(self.url + path, self.dest, sha256=SHA, resume=True)
                self.assertEqual(sha256_of(self.dest), SHA)
                self.assertEqual([part for _path, part in Site.asked][:len(asked)], asked)
                self.assertFalse(self.part.exists())
        self.part.write_bytes(b"x" * 50)                      # what was there is not the beginning of it
        self.dest.unlink()
        self.refused(E_CHECKSUM, "/file", sha256=SHA, resume=True)
        self.net.download(self.url + "/file", self.dest, sha256=SHA, resume=True)
        self.assertEqual(sha256_of(self.dest), SHA)

    def test_tried_again(self):
        """A connection that is cut goes on from where it was, and a busy site is asked again; it does not say how long to wait."""
        for path, asked in (("/cut", ["", "bytes=1000-", "bytes=2000-"]), ("/reset", ["", ""]), ("/busy", [""] * 3)):
            with self.subTest(path):
                Site.asked.clear()
                self.slept.clear()
                self.net.download(self.url + path, self.dest, sha256=SHA)
                self.assertEqual(([part for _path, part in Site.asked], self.slept), (asked, [net.PAUSE] * (len(asked) - 1)))
        self.assertEqual(self.net.get_json(self.url + "/json"), {"a": 1})

    def test_what_had_come_stays(self):
        """A site that is down does not throw away what an earlier run had: only one that says that there is no more of it."""
        self.part.write_bytes(BODY[:1000])
        for path, tries in (("/off", net.TRIES), ("/none", 1)):
            Site.asked.clear()
            self.refused(E_DOWNLOAD, path, resume=True)
            self.assertEqual((len(Site.asked), self.part.read_bytes()), (tries, BODY[:1000]))

    def test_nothing_answers(self):
        """The first one waits; the ones that follow ask once, until one goes well."""
        away = "https://localhost:9/x"
        self.assertIsNone(self.net.get_text(away))
        self.assertEqual(len(self.slept), net.TRIES - 1)
        self.assertIsNone(self.net.get_text(away))
        self.assertEqual(len(self.slept), net.TRIES - 1)
        self.net.get_text(self.url + "/json")
        self.assertIsNone(self.net.get_text(away))
        self.assertEqual(len(self.slept), 2 * (net.TRIES - 1))

    def test_why(self):
        """What is said is what happened: only a connection is the connection's fault."""
        said = {}
        for path in ("/none", "/off"):
            with self.assertRaises(KinobuError) as e:
                self.net.download(self.url + path, self.dest)
            said[path] = f"{e.exception.message} · {e.exception.hint}"
        with mock.patch.dict(os.environ), self.assertRaises(KinobuError) as e:
            del os.environ["CURL_CA_BUNDLE"]
            self.net.download(self.url + "/file", self.dest)
        self.assertIn("date and the time", e.exception.hint)
        self.assertIn("not there any more", said["/none"])
        self.assertIn("answered 503", said["/off"])
        self.assertIn("free space", net.why(23, 200)[1])
        self.assertIn("internet connection", net.why(6, 0)[1])

    def test_small_answers(self):
        """A text, a JSON, and None when there is none."""
        self.assertEqual(self.net.get_text(self.url + "/json"), '{"a": 1}')
        self.assertEqual(self.net.get_json(self.url + "/json"), {"a": 1})
        self.assertIsNone(self.net.get_json(self.url + "/page"))
        self.assertIsNone(self.net.get_json(self.url + "/none"))

    def test_on_a_terminal(self):
        """The megabytes that arrived, on the live line."""
        shown = []
        self.ui.tty = True
        live = self.ui.live
        with mock.patch.object(self.ui, "live", lambda text: shown.append(text) or live(text)):
            self.net.download(self.url + "/file", self.dest)
        self.assertEqual(shown[0](), "connecting…")
        self.part.write_bytes(b"x" * 3 * 1048576)
        self.assertEqual(shown[0](), "3 MB downloaded")


if __name__ == "__main__":
    unittest.main()
