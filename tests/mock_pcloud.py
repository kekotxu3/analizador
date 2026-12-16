"""Servidor HTTP que imita la API de pCloud para los tests (solo localhost)."""

import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USER = "test@example.com"
PASSWORD = "secreta"
PASSWORD_N = "secretañ"
DIGEST = "deadbeefdigest"
TOKEN = "TOKEN123"


def _expected_passworddigest():
    username_sha1 = hashlib.sha1(USER.lower().encode("utf-8")).hexdigest()
    return hashlib.sha1((PASSWORD + username_sha1 + DIGEST).encode("utf-8")).hexdigest()


def _plain_ok(params, password):
    return params.get("username") == USER and params.get("password") == password


def _digest_ok(params):
    return (
        params.get("username") == USER
        and params.get("digest") == DIGEST
        and params.get("passworddigest") == _expected_passworddigest()
    )


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        params = {key: values[0] for key, values in parse_qs(url.query).items()}
        mock = self.server.mock
        if url.path == "/getdigest":
            self._reply({"result": 0, "digest": DIGEST})
        elif url.path == "/userinfo":
            if mock is not None and params.get("username"):
                mock.login_params = params
                mock.login_attempts.append(dict(params))
            if (
                params.get("auth") == TOKEN
                or _plain_ok(params, PASSWORD)
                or _plain_ok(params, PASSWORD_N)
                or _digest_ok(params)
            ):
                self._reply({"result": 0, "auth": TOKEN, "user": {"email": USER}})
            else:
                self._reply({"result": 2000, "error": "Log in failed."})
        elif url.path == "/login":
            if mock is not None and params.get("username"):
                mock.login_params = params
                mock.login_attempts.append(dict(params))
            if _digest_ok(params) or _plain_ok(params, PASSWORD) or _plain_ok(params, PASSWORD_N):
                self._reply({"result": 0, "auth": TOKEN, "user": {"email": USER}})
            else:
                self._reply({"result": 2000, "error": "Log in failed."})
        elif url.path == "/mkdir":
            try:
                padre = int(params.get("folderid", 0))
            except ValueError:
                padre = 0
            nombre = params.get("name", "")
            mock.folders.append((padre, nombre))
            nuevo = len(mock.folders) + 100  # ids deterministas 101, 102...
            self._reply({"result": 0, "metadata": {"folderid": nuevo, "name": nombre, "isfolder": True}})
        else:
            self._reply({"result": 1000, "error": "unknown method"})

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if url.path == "/uploadfile":
            names = re.findall(rb'filename="([^"]+)"', body)
            folderid = re.search(rb'name="folderid"\r\n\r\n(\d+)', body)
            self.server.mock.upload_folderids.append(int(folderid.group(1)) if folderid else None)
            self.server.mock.uploads.extend(names)
            self.server.mock.bodies.append(body)
            self._reply({"result": 0, "metadata": [{"name": name.decode()} for name in names]})
        else:
            self._reply({"result": 1000, "error": "unknown method"})


class MockPCloudServer:
    def __init__(self):
        self.uploads = []
        self.bodies = []
        self.folders = []          # carpetas creadas con /mkdir: (padre, nombre)
        self.upload_folderids = []  # folderid usado en cada /uploadfile
        self.login_params = None
        self.login_attempts = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.mock = self
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.httpd.shutdown()
        self.httpd.server_close()
