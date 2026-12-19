import pytest
import requests

from espectrometria import flujo, sentinel
from espectrometria.web import crear_app


def cliente(tmp_path):
    return crear_app(tmp_path / "datos", tmp_path / "salidas").test_client()


@pytest.fixture
def sin_red(monkeypatch):
    """Cualquier llamada a la red falla el test: estos tests no deben descargar nada."""
    def prohibido(*a, **k):
        raise AssertionError("el test intentó usar la red")
    monkeypatch.setattr(sentinel.red, "post_json", prohibido)
    monkeypatch.setattr(sentinel.red, "get_json", prohibido)
    monkeypatch.setattr(sentinel.red, "get", prohibido)


def test_inicio(tmp_path):
    r = cliente(tmp_path).get("/")
    assert r.status_code == 200 and "Sentinel-2" in r.text and "atmósfera" in r.text


B = "/sentinel?zona=&oeste={}&sur={}&este={}&norte={}"


@pytest.mark.parametrize("url, texto", [
    ("/sentinel?zona=&oeste=1&sur=2&este=&norte=", "cuatro límites"),
    (B.format("abc", 1, 2, 3), "números"),
    (B.format(10, 5, 1, 6), "Recuadro inválido"),
    (B.format(0, 0, 2, 2), "demasiado grande"),
    ("/atmosfera?zona=&oeste=0&sur=0&este=3&norte=3", "demasiado grande"),
])
def test_bbox_errores_claros(tmp_path, sin_red, url, texto):
    r = cliente(tmp_path).get(url)
    assert r.status_code == 400 and texto in r.text


def test_fecha_invalida_y_rango_invertido(tmp_path, sin_red):
    c = cliente(tmp_path)
    assert "AAAA-MM-DD" in c.get("/sentinel?zona=sahara&desde=ayer").text
    assert "posterior" in c.get("/sentinel?zona=sahara&desde=2026-05-01&hasta=2026-01-01").text


def test_sin_escenas_ofrece_boton_con_nubes(tmp_path, monkeypatch):
    def falla(*a, **k):
        raise sentinel.SinEscenas("No hay escenas", 37.2)
    monkeypatch.setattr(flujo, "sentinel_zona", falla)
    r = cliente(tmp_path).get("/sentinel?zona=sahara&nubes=5")
    assert r.status_code == 400
    assert "Usar 38 % de nubes" in r.text and 'name="nubes" value="38"' in r.text


def test_error_de_red_es_502_y_legible(tmp_path, monkeypatch):
    def falla(*a, **k):
        raise requests.ConnectionError("HTTPSConnectionPool...")
    monkeypatch.setattr(flujo, "epic", falla)
    r = cliente(tmp_path).get("/epic")
    assert r.status_code == 502 and "No se pudo contactar" in r.text and "HTTPSConnectionPool" not in r.text


def test_error_de_flujo_no_es_500(tmp_path, monkeypatch):
    def falla(*a, **k):
        raise OSError("disco lleno")
    monkeypatch.setattr(flujo, "epic", falla)
    r = cliente(tmp_path).get("/epic")
    assert r.status_code == 400 and "disco lleno" in r.text


def test_formulario_conserva_valores(tmp_path, monkeypatch):
    monkeypatch.setattr(flujo, "sentinel_zona", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    r = cliente(tmp_path).get("/sentinel?zona=&oeste=-74.1&sur=4.6&este=-74&norte=4.7&nubes=33")
    assert 'value="-74.1"' in r.text and 'value="33"' in r.text


def test_no_sale_de_la_carpeta(tmp_path):
    (tmp_path / "salidas").mkdir()
    assert cliente(tmp_path).get("/salidas/../secreto.txt").status_code == 404
