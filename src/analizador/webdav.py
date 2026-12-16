"""Subida de ficheros a nubes WebDAV usando solo la librería estándar.

WebDAV es un protocolo estándar con autenticación básica sobre HTTPS, así que
funciona igual con varias nubes gratuitas y no depende de APIs propietarias
que cambian con el tiempo (como le pasó al digest de pCloud):

- Koofr: 10 GB gratis, sin caducidad (app.koofr.net). En la web de Koofr hay
  que generar una "contraseña de aplicación" (Preferencias > Contraseñas) y
  usarla como contraseña aquí.
- Yandex Disk: 5 GB gratis (webdav.yandex.com). También usa contraseña de
  aplicación (id.yandex.com > Seguridad > Contraseñas de aplicación).
- Nextcloud: cualquier servidor propio o de un proveedor, con la contraseña
  normal o de aplicación.

Solo se guardan las credenciales en ~/.config/analizador/nube.json con
permisos 600 (nunca en claro fuera de ahí).
"""

import base64
import os
import time
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT_S = 60

KOOFR_DEFAULT = "https://app.koofr.net/dav/Koofr"
YANDEX_DEFAULT = "https://webdav.yandex.com"


def koofr_url():
    """URL WebDAV de Koofr (sobreescribible con ANALIZADOR_KOOFR_DAV, p. ej. en tests)."""
    return os.environ.get("ANALIZADOR_KOOFR_DAV") or KOOFR_DEFAULT


def yandex_url():
    """URL WebDAV de Yandex Disk (sobreescribible con ANALIZADOR_YANDEX_DAV)."""
    return os.environ.get("ANALIZADOR_YANDEX_DAV") or YANDEX_DEFAULT


class WebdavError(Exception):
    def __init__(self, message, status=None, url=None):
        super().__init__(message)
        self.status = status
        self.url = url


class Webdav:
    """Cliente WebDAV mínimo: comprobar el login y subir ficheros."""

    def __init__(self, url, user, password):
        self.url = url.rstrip("/")
        self.user = user.strip()
        self.password = password
        token = base64.b64encode(f"{self.user}:{self.password}".encode("utf-8")).decode("ascii")
        self.headers = {"Authorization": f"Basic {token}"}
        self.attempts = []  # historial de peticiones (para el diagnóstico)

    def _request(self, method, url, body=None, headers=None):
        request_headers = dict(self.headers)
        request_headers.update(headers or {})
        request = urllib.request.Request(url, data=body, method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                status, content = response.status, response.read()
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = error.read().decode("utf-8", "replace")[:200]
            except OSError:
                pass
            self.attempts.append({
                "method": method, "url": url, "ok": False,
                "status": error.code, "error": detail or error.reason,
            })
            _debug_log(f"{method} {url} -> HTTP {error.code} {detail}")
            if error.code in (401, 403):
                raise WebdavError(
                    "credenciales rechazadas por el servidor (HTTP "
                    f"{error.code}); revisa usuario y contraseña de aplicación",
                    status=error.code, url=url,
                ) from None
            raise WebdavError(f"HTTP {error.code} en {url}", status=error.code, url=url) from None
        except urllib.error.URLError as error:
            self.attempts.append({
                "method": method, "url": url, "ok": False,
                "status": None, "error": str(error.reason),
            })
            _debug_log(f"{method} {url} -> sin conexión: {error.reason}")
            raise WebdavError(f"sin conexión con {url}: {error.reason}", url=url) from None
        self.attempts.append({"method": method, "url": url, "ok": True, "status": status, "error": ""})
        _debug_log(f"{method} {url} -> HTTP {status}")
        return status, content

    def check(self):
        """Comprueba las credenciales con un PROPFIND de la raíz."""
        self._request("PROPFIND", self.url + "/", headers={"Depth": "0"})
        return True

    def ensure_dir(self, folder):
        """Crea la carpeta de destino (y las intermedias) si no existen.

        folder puede ser 'analizador' o una ruta relativa 'analizador/16-12-2026'.
        """
        actual = self.url
        for segmento in [s for s in folder.split("/") if s]:
            actual = f"{actual}/{urllib.parse.quote(segmento)}"
            try:
                self._request("PROPFIND", actual, headers={"Depth": "0"})
                continue
            except WebdavError as error:
                if error.status != 404:
                    raise
            self._request("MKCOL", actual)

    def upload(self, path, folder="analizador"):
        """Sube un fichero local a <carpeta>/ en la nube; devuelve el nombre."""
        self.ensure_dir(folder)
        name = os.path.basename(path)
        with open(path, "rb") as handle:
            content = handle.read()
        destino = "/".join(urllib.parse.quote(s) for s in [s for s in folder.split("/") if s])
        target = f"{self.url}/{destino}/{urllib.parse.quote(name)}"
        self._request("PUT", target, body=content, headers={"Content-Type": "application/octet-stream"})
        return name


def _debug_log(message):
    """Con ANALIZADOR_CLOUD_DEBUG=1 deja rastro de cada petición en nube_debug.log."""
    if not os.environ.get("ANALIZADOR_CLOUD_DEBUG"):
        return
    try:
        from .cloud import config_dir

        path = os.path.join(config_dir(), "nube_debug.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [webdav] {message}\n")
    except OSError:
        pass
