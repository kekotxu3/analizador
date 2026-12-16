"""Subida de ficheros a la nube (pCloud) usando solo la librería estándar.

pCloud ofrece 10 GB gratis y su API oficial permite iniciar sesión con email y
contraseña (login con digest SHA-1), así que no hacen falta dependencias
externas ni claves de desarrollador. Solo se guarda el token de sesión, nunca
la contraseña.
"""

import hashlib
import http.client
import json
import os
import pwd
import re
import time
import urllib.parse

DEFAULT_API = "https://api.pcloud.com"
EU_API = "https://eapi.pcloud.com"
TIMEOUT_S = 60


def config_candidates():
    """Directorios de configuración por orden de preferencia.

    Con sudo se usa el home del usuario que lo invocó (y no el de root), para
    que la nube configurada una sola vez sirva igual con y sin sudo. Si no se
    encuentra ahí, se mira también en el home de root (configuraciones
    antiguas), para que la sesión no se "pierda" nunca al actualizar.
    """
    override = os.environ.get("ANALIZADOR_CONFIG_DIR")
    if override:
        return [override]
    dirs = []
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user:
        try:
            dirs.append(os.path.join(pwd.getpwnam(sudo_user).pw_dir, ".config", "analizador"))
        except KeyError:
            pass
    dirs.append(os.path.join(os.path.expanduser("~"), ".config", "analizador"))
    unicos = []
    for directory in dirs:
        if directory not in unicos:
            unicos.append(directory)
    return unicos


def config_dir():
    return config_candidates()[0]


def config_path():
    return os.path.join(config_dir(), "nube.json")


def _valid_config(data):
    if not isinstance(data, dict) or not data.get("user"):
        return False
    if data.get("tipo") == "webdav" and data.get("password") and data.get("url"):
        return True
    return bool(data.get("auth"))


def load_config():
    # Busca la configuración en todos los homes posibles (usuario y root):
    # así no hace falta volver a meter la contraseña tras una actualización
    # ni por haberla configurado con o sin sudo.
    for directory in config_candidates():
        try:
            with open(os.path.join(directory, "nube.json"), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if _valid_config(data):
            return data
    return None


def save_config(data):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    # Si se ejecuta con sudo, el fichero queda del usuario real (no de root),
    # para que también funcione sin sudo y no sea "de root".
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user:
        try:
            entrada = pwd.getpwnam(sudo_user)
            os.chown(path, entrada.pw_uid, entrada.pw_gid)
            os.chown(os.path.dirname(path), entrada.pw_uid, entrada.pw_gid)
        except (KeyError, OSError):
            pass
    return path


def clear_config():
    for directory in config_candidates():
        try:
            os.remove(os.path.join(directory, "nube.json"))
        except OSError:
            pass


class PCloudError(Exception):
    def __init__(self, code, message, host=None, endpoint=None):
        super().__init__(message)
        self.code = code
        self.host = host
        self.endpoint = endpoint


def password_digest(username, password, digest):
    """Fórmula oficial de pCloud: sha1(password + sha1(username_minúsculas) + digest)."""
    username_sha1 = hashlib.sha1(username.lower().encode("utf-8")).hexdigest()
    return hashlib.sha1((password + username_sha1 + digest).encode("utf-8")).hexdigest()


def _debug_log(message):
    """Con ANALIZADOR_CLOUD_DEBUG=1 deja rastro de cada petición en nube_debug.log."""
    if not os.environ.get("ANALIZADOR_CLOUD_DEBUG"):
        return
    try:
        path = os.path.join(config_dir(), "nube_debug.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def _multipart(params, files):
    boundary = "----analizador" + os.urandom(12).hex()
    chunks = []
    for key, value in params.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        )
    for fieldname, filename, content in files:
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{fieldname}"; '
                f'filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'
            ).encode()
            + content
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class PCloud:
    def __init__(self, api=None, auth=None):
        self.api = api or os.environ.get("ANALIZADOR_PCLOUD_API") or DEFAULT_API
        self.auth = auth
        self._folders = {}  # cache de rutas creadas: "analizador" -> id, "analizador/16-12-2026" -> id
        self.attempts = []  # historial de intentos de login (host, endpoint, resultado)

    def _call(self, endpoint, params=None, files=None, method="GET"):
        params = dict(params or {})
        if self.auth:
            params.setdefault("auth", self.auth)
        url = urllib.parse.urlsplit(self.api)
        conn_cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        path = (url.path.rstrip("/") + "/" + endpoint) if url.path else "/" + endpoint
        conn = conn_cls(url.netloc, timeout=TIMEOUT_S)
        try:
            if files:
                body, content_type = _multipart(params, files)
                conn.request("POST", path, body=body, headers={"Content-Type": content_type})
            elif method == "POST":
                conn.request("POST", path, body=urllib.parse.urlencode(params).encode(),
                             headers={"Content-Type": "application/x-www-form-urlencoded"})
            else:
                conn.request("GET", path + "?" + urllib.parse.urlencode(params))
            response = conn.getresponse()
            data = json.loads(response.read().decode("utf-8"))
        finally:
            conn.close()
        _debug_log(f"{self.api} {method} /{endpoint} -> {json.dumps(data)[:300]}")
        if data.get("result") not in (0, None):
            raise PCloudError(data.get("result"), data.get("error") or f"error {data.get('result')}",
                              host=self.api, endpoint=endpoint)
        return data

    def login(self, user, password):
        """Inicia sesión con email y contraseña; guarda el token en self.auth.

        Desde noviembre de 2026 pCloud retiró la autenticación digest (siempre
        devuelve error de login), así que el primer intento es la contraseña
        normal por HTTPS, probada en /login y /userinfo y en ambos centros de
        datos (api.pcloud.com EE.UU. y eapi.pcloud.com Europa). El digest se
        conserva solo como último recurso.
        """
        user = user.strip().lower()
        hosts = [self.api]
        if os.environ.get("ANALIZADOR_PCLOUD_API") is None and self.api == DEFAULT_API:
            hosts.append(EU_API)
        last_error = None
        for host in hosts:
            self.api = host
            try:
                data = self._login_attempt(user, password)
                self.auth = data["auth"]
                return data
            except PCloudError as error:
                last_error = error
        raise PCloudError(
            last_error.code,
            f"{last_error} — probado en {', '.join(hosts)}",
            host=last_error.host,
            endpoint=last_error.endpoint,
        )

    def _login_attempt(self, user, password):
        # Orden validado contra la API real en diciembre de 2026: la contraseña
        # plana por HTTPS es la vía que funciona; el digest fue retirado.
        variants = (
            ("login", {"username": user, "password": password, "getauth": 1}, "GET"),
            ("userinfo", {"username": user, "password": password, "getauth": 1}, "GET"),
            ("login", {"username": user, "password": password, "getauth": 1}, "POST"),
        )
        last_error = None
        for endpoint, params, method in variants:
            try:
                return self._call(endpoint, params, method=method)
            except PCloudError as error:
                self.attempts.append({
                    "host": self.api,
                    "endpoint": endpoint,
                    "method": method,
                    "ok": False,
                    "code": error.code,
                    "error": str(error),
                })
                last_error = error
        # Último recurso: digest (retirado por pCloud; por si lo restauran).
        try:
            digest = self._call("getdigest")["digest"]
            return self._call(
                "login",
                {
                    "username": user,
                    "digest": digest,
                    "passworddigest": password_digest(user, password, digest),
                    "getauth": 1,
                },
            )
        except PCloudError as error:
            self.attempts.append({
                "host": self.api,
                "endpoint": "login+digest",
                "method": "GET",
                "ok": False,
                "code": error.code,
                "error": str(error),
            })
            raise

    def check(self):
        self._call("userinfo")
        return True

    def ensure_folder(self, ruta):
        """Crea la ruta de carpetas ('analizador/16-12-2026') y devuelve su id."""
        folderid = 0
        clave = ""
        for parte in [p for p in ruta.split("/") if p]:
            clave = f"{clave}/{parte}" if clave else parte
            if clave not in self._folders:
                data = self._call("mkdir", {"folderid": folderid, "name": parte})
                folderid = ((data.get("metadata") or {}).get("folderid")) or folderid
                self._folders[clave] = folderid
            folderid = self._folders[clave]
        return folderid

    def upload(self, path, folderid=0):
        with open(path, "rb") as handle:
            content = handle.read()
        data = self._call(
            "uploadfile",
            {"folderid": folderid},
            files=[("files", os.path.basename(path), content)],
        )
        return data


def client_from_config(config=None):
    config = config if config is not None else load_config()
    if not config:
        return None
    if config.get("tipo") == "webdav":
        from .webdav import Webdav

        return Webdav(url=config["url"], user=config["user"], password=config["password"])
    return PCloud(api=config.get("api"), auth=config["auth"])


FECHA_SUBCARPETA = re.compile(r"(\d{2}-\d{2}-\d{4})_\d{2}-\d{2}-\d{2}")


def fecha_subcarpeta(path):
    """Subcarpeta diaria para un fichero: saca la fecha del nombre del analisis
    (p. ej. 'analisis_(16-12-2026_18-45-30).jsonl') o, si no encaja, de su
    fecha de modificacion; ultimo recurso, la fecha actual."""
    match = FECHA_SUBCARPETA.search(os.path.basename(path))
    if match:
        return match.group(1)
    try:
        return time.strftime("%d-%m-%Y", time.localtime(os.path.getmtime(path)))
    except OSError:
        return time.strftime("%d-%m-%Y")


def upload_files(paths, folderid=0):
    """Sube ficheros con la sesión guardada; devuelve (subidos, errores)."""
    config = load_config()
    if not config:
        return [], ["No hay sesión de nube configurada"]
    client = client_from_config(config)
    uploaded, errors = [], []
    for path in paths:
        try:
            if config.get("tipo") == "webdav":
                uploaded.append(client.upload(path, folder=f"analizador/{fecha_subcarpeta(path)}"))
                continue
            folder = client.ensure_folder(f"analizador/{fecha_subcarpeta(path)}")
            data = client.upload(path, folderid=folder)
            names = [
                item.get("name")
                for item in (data.get("metadata") or [])
                if isinstance(item, dict)
            ]
            uploaded.append(names[0] if names else os.path.basename(path))
        except Exception as error:  # PCloudError, WebdavError, OSError...
            errors.append(f"{os.path.basename(path)}: {error}")
    return uploaded, errors
