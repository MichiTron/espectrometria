"""HTTP con requests: una sesión compartida con reintentos ante fallos temporales del servidor."""
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_sesion = requests.Session()
_sesion.headers["User-Agent"] = "espectrometria/0.1 (proyecto educativo)"
# 3 reintentos con espera creciente ante 429/5xx; POST incluido porque la búsqueda STAC no modifica nada.
_sesion.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET", "POST"))))


def _pedir(metodo, url, timeout, **kw):
    r = _sesion.request(metodo, url, timeout=timeout, **kw)
    r.raise_for_status()  # requests no falla solo con 4xx/5xx
    return r


def get(url, timeout=60):
    return _pedir("GET", url, timeout).content


def get_json(url, timeout=60, params=None):
    return _pedir("GET", url, timeout, params=params).json()


def post_json(url, cuerpo, timeout=60):
    return _pedir("POST", url, timeout, json=cuerpo).json()
