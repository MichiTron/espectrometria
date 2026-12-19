import math

import pytest

from espectrometria import atmosfera, flujo, sentinel


@pytest.mark.parametrize("desde, hasta, dias, esperado", [
    (None, None, None, ("2026-12-15", "2026-12-17")),            # por defecto: 3 días hasta la última
    ("2026-12-01", "2026-12-10", None, ("2026-12-01", "2026-12-10")),  # rango entero
    ("2026-12-01", "2026-12-10", 3, ("2026-12-08", "2026-12-10")),     # días recorta por el final
    ("2026-12-09", "2026-12-10", 5, ("2026-12-09", "2026-12-10")),     # días no amplía el rango
    (None, "2026-12-10", 2, ("2026-12-09", "2026-12-10")),
])
def test_rango_epic(desde, hasta, dias, esperado):
    assert flujo.rango_epic(desde, hasta, dias, "2026-12-17") == esperado


def test_rango_epic_invertido():
    with pytest.raises(ValueError, match="posterior"):
        flujo.rango_epic("2026-12-10", "2026-12-01", None, "2026-12-17")


def _item(dia, nubes, bbox=(-1, -1, 1, 1)):
    return {"id": dia, "bbox": list(bbox), "properties": {"datetime": f"{dia}T10:00:00Z", "eo:cloud_cover": nubes}}


def test_buscar_sin_escenas_da_la_nubosidad_minima(monkeypatch):
    llamadas = []

    def post(url, cuerpo):
        llamadas.append(cuerpo)
        con_filtro = "query" in cuerpo
        return {"features": [] if con_filtro else [_item("2026-01-01", 64.0), _item("2026-02-01", 37.2)]}
    monkeypatch.setattr(sentinel.red, "post_json", post)
    with pytest.raises(sentinel.SinEscenas) as e:
        sentinel.buscar((-0.1, -0.1, 0.1, 0.1), "2026-01-01", "2026-03-01", 10)
    assert e.value.nubes_min == 37.2 and "37.2" in str(e.value)
    assert llamadas[0]["query"] == {"eo:cloud_cover": {"lte": 10}}


def test_buscar_sin_ninguna_escena_que_cubra(monkeypatch):
    monkeypatch.setattr(sentinel.red, "post_json", lambda u, c: {"features": [_item("2026-01-01", 5, (0, 0, 1, 1))]})
    with pytest.raises(sentinel.SinEscenas, match="borde") as e:
        sentinel.buscar((-0.1, -0.1, 0.1, 0.1), "2026-01-01", "2026-03-01", 10)
    assert e.value.nubes_min is None


def test_buscar_pagina(monkeypatch):
    paginas = iter([
        {"features": [_item("2026-01-01", 1)], "links": [{"rel": "next", "href": "u2", "body": {"next": "t"}}]},
        {"features": [_item("2026-02-01", 2)], "links": []},
    ])
    monkeypatch.setattr(sentinel.red, "post_json", lambda u, c: next(paginas))
    assert [i["id"] for i in sentinel.buscar((-0.1, -0.1, 0.1, 0.1), "2026-01-01", "2026-03-01")] == ["2026-01-01", "2026-02-01"]


def test_validar_bbox():
    assert sentinel.validar_bbox((-60.45, -2.6, -60.35, -2.5))
    for malo in [(1, 0, 0, 1), (0, 1, 1, 0), (0, 0, 0.6, 0.1), (-200, 0, -199.9, 0.1)]:
        with pytest.raises(ValueError):
            sentinel.validar_bbox(malo)


def test_indices_sin_division_por_cero():
    e = {b: 0.0 for b in sentinel.BANDAS}
    ind = sentinel.indices(e)
    assert math.isnan(ind["ndvi"]) and math.isnan(ind["arcillas"])


def test_tendencia_global_salta_comentarios_y_huecos(monkeypatch):
    texto = "# cabecera\n  2015  1  2015.042  399.50  0.1\n  2016  2  2016.125  -9.99  -9.99\n  2026  9  2026.708  425.14  0.10\n"
    monkeypatch.setattr(atmosfera.red, "get", lambda url: texto.encode())
    assert atmosfera.tendencia_global("co2") == [("2015-01", 399.5), ("2026-09", 425.14)]


def test_local_promedia_por_dia_e_ignora_huecos(monkeypatch):
    h = {"time": ["2026-12-01T00:00", "2026-12-01T01:00", "2026-12-02T00:00"],
         "carbon_dioxide": [420.0, 422.0, None], "ozone": [10.0, None, 30.0]}
    monkeypatch.setattr(atmosfera.red, "get_json", lambda *a, **k: {"hourly": h})
    r = atmosfera.local(0, 0, "2026-12-01", "2026-12-02")
    assert r == {"2026-12-01": {"carbon_dioxide": 421.0, "ozone": 10.0}, "2026-12-02": {"ozone": 30.0}}


def test_flujo_sentinel_descarta_escenas_sin_pixeles(monkeypatch, tmp_path):
    monkeypatch.setattr(sentinel, "buscar", lambda *a: [_item("2026-01-01", 1), _item("2026-02-01", 1)])
    bueno = {b: 0.1 for b in sentinel.BANDAS} | {"nir": 0.3, "validos": 0.9}
    monkeypatch.setattr(sentinel, "espectro", lambda it, bbox: bueno if it["id"] == "2026-02-01" else {"validos": 0.0})
    r = flujo.sentinel_zona("sahara", salida=tmp_path, aviso=lambda *a: None)
    assert [f["fecha"] for f in r["filas"]] == ["2026-02-01"] and "descartada" in r["avisos"][0]
