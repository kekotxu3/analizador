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
import urllib.parse

DEFAULT_API = "https://api.pcloud.com"
EU_API = "https://eapi.pcloud.com"
TIMEOUT_S = 60


def config_dir():
    return os.environ.get("ANALIZADOR_CONFIG_DIR") or os.path.join(
        os.path.expanduser("~"), ".config", "analizador"
    )


def config_path():
    return os.path.join(config_dir(), "nube.json")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and data.get("auth") and data.get("user"):
        return data
    return None


def save_config(data):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    return path


def clear_config():
    try:
        os.remove(config_path())
    except OSError:
        pass


class PCloudError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def password_digest(username, password, digest):
    """Fórmula oficial de pCloud: sha1(password + sha1(username_minúsculas) + digest)."""
    username_sha1 = hashlib.sha1(username.lower().encode("utf-8")).hexdigest()
    return hashlib.sha1((password + username_sha1 + digest).encode("utf-8")).hexdigest()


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

    def _call(self, endpoint, params=None, files=None):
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
            else:
                conn.request("GET", path + "?" + urllib.parse.urlencode(params))
            response = conn.getresponse()
            data = json.loads(response.read().decode("utf-8"))
        finally:
            conn.close()
        if data.get("result") not in (0, None):
            raise PCloudError(data.get("result"), data.get("error") or f"error {data.get('result')}")
        return data

    def login(self, user, password):
        """Inicia sesión con email y contraseña; guarda el token en self.auth.

        Prueba primero la contraseña normal por HTTPS (método recomendado por
        pCloud para SSL) y, si falla, la autenticación digest oficial. Si la
        cuenta está en el centro de datos europeo reintenta con eapi.pcloud.com.
        """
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
        raise last_error

    def _login_attempt(self, user, password):
        digest = self._call("getdigest")["digest"]
        # Orden igual al SDK oficial de pCloud (tomgross/pcloud): userinfo con
        # digest + passworddigest es su método de login por defecto; después se
        # prueba la contraseña plana por HTTPS (userinfo) y el endpoint login.
        variants = (
            (
                "userinfo",
                {
                    "username": user,
                    "digest": digest,
                    "passworddigest": password_digest(user, password, digest),
                    "getauth": 1,
                },
            ),
            ("userinfo", {"username": user, "password": password, "getauth": 1}),
            (
                "login",
                {
                    "username": user,
                    "digest": digest,
                    "passworddigest": password_digest(user, password, digest),
                    "getauth": 1,
                },
            ),
        )
        last_error = None
        for endpoint, params in variants:
            try:
                return self._call(endpoint, params)
            except PCloudError as error:
                last_error = error
        raise last_error

    def check(self):
        self._call("userinfo")
        return True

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
    return PCloud(api=config.get("api"), auth=config["auth"])


def upload_files(paths, folderid=0):
    """Sube ficheros con la sesión guardada; devuelve (subidos, errores)."""
    client = client_from_config()
    if client is None:
        return [], ["No hay sesión de nube configurada"]
    uploaded, errors = [], []
    for path in paths:
        try:
            data = client.upload(path, folderid=folderid)
            names = [
                item.get("name")
                for item in (data.get("metadata") or [])
                if isinstance(item, dict)
            ]
            uploaded.append(names[0] if names else os.path.basename(path))
        except (PCloudError, OSError) as error:
            errors.append(f"{os.path.basename(path)}: {error}")
    return uploaded, errors
