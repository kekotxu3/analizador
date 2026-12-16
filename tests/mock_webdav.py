"""Servidor WebDAV de prueba (localhost) que imita a Koofr/Yandex/Nextcloud.

Implementa lo justo que usa el cliente: PROPFIND (207 o 404), MKCOL (201) y
PUT (201), con autenticación básica. Registra las carpetas creadas y los
cuerpos subidos para que los tests los verifiquen.
"""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USER = "test@example.com"
PASSWORD = "secretañ"
ROOT = "/dav/Koofr"


class MockWebdavServer:
    def __init__(self, user=USER, password=PASSWORD):
        self.user = user
        self.password = password
        self.folders = set()
        self.files = {}  # ruta -> contenido (bytes)
        self.requests = []
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _auth_ok(self):
                header = self.headers.get("Authorization", "")
                if not header.startswith("Basic "):
                    return False
                try:
                    decoded = base64.b64decode(header[6:]).decode("utf-8")
                except Exception:
                    return False
                return decoded == f"{state.user}:{state.password}"

            def _respond(self, status, body=b""):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _handle(self):
                state.requests.append((self.command, self.path))
                if not self._auth_ok():
                    self._respond(401)
                    return
                # registra la URL completa (http://host/ruta) como el cliente
                host = self.headers.get("Host", "127.0.0.1")
                path = (f"http://{host}{self.path}").rstrip("/")
                if path == state.ROOT:
                    if self.command == "PROPFIND":
                        self._respond(207)
                    else:
                        self._respond(405)
                    return
                if not path.startswith(state.ROOT + "/"):
                    self._respond(404)
                    return
                if self.command == "PROPFIND":
                    if path in state.folders or path in state.files:
                        self._respond(207)
                    else:
                        self._respond(404)
                elif self.command == "MKCOL":
                    if path in state.folders:
                        self._respond(405)
                    else:
                        state.folders.add(path)
                        self._respond(201)
                elif self.command == "PUT":
                    length = int(self.headers.get("Content-Length", 0))
                    state.files[path] = self.rfile.read(length)
                    self._respond(201)
                else:
                    self._respond(405)

            do_PROPFIND = _handle
            do_MKCOL = _handle
            do_PUT = _handle

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self.ROOT = f"http://127.0.0.1:{self._server.server_port}{ROOT}"
        self.url = self.ROOT

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    def uploaded_json(self, name):
        for path, content in self.files.items():
            if path.endswith("/" + name):
                return json.loads(content.decode("utf-8"))
        raise AssertionError(f"no se subió {name}")

    def __enter__(self):
        return self.start()

    def __exit__(self, *args):
        self.stop()
