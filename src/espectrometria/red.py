"""HTTP mínimo con la biblioteca estándar."""
import json
import urllib.request

_UA = {"User-Agent": "espectrometria/0.1 (proyecto educativo)"}


def _abrir(req, timeout):
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get(url, timeout=60):
    return _abrir(urllib.request.Request(url, headers=_UA), timeout)


def get_json(url, timeout=60):
    return json.loads(get(url, timeout))


def post_json(url, cuerpo, timeout=60):
    req = urllib.request.Request(
        url, json.dumps(cuerpo).encode(), {**_UA, "Content-Type": "application/json"}
    )
    return json.loads(_abrir(req, timeout))
