from espectrometria import flujo
from espectrometria.web import crear_app


def cliente(tmp_path):
    return crear_app(tmp_path / "datos", tmp_path / "salidas").test_client()


def test_inicio(tmp_path):
    r = cliente(tmp_path).get("/")
    assert r.status_code == 200 and "Sentinel-2" in r.text


def test_bbox_invalido_muestra_error(tmp_path):
    r = cliente(tmp_path).get("/sentinel?bbox=10,5,1,2")
    assert r.status_code == 400 and "bbox inválido" in r.text


def test_fecha_invalida_muestra_error(tmp_path):
    assert cliente(tmp_path).get("/sentinel?zona=sahara&desde=ayer").status_code == 400


def test_error_de_flujo_no_es_500(tmp_path, monkeypatch):
    def falla(*a, **k):
        raise OSError("sin red")
    monkeypatch.setattr(flujo, "epic", falla)
    r = cliente(tmp_path).get("/epic")
    assert r.status_code == 400 and "sin red" in r.text


def test_no_sale_de_la_carpeta(tmp_path):
    (tmp_path / "salidas").mkdir()
    assert cliente(tmp_path).get("/salidas/../secreto.txt").status_code == 404
