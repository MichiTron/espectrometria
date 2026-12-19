import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds

from espectrometria import red, sentinel

BBOX = (0, 0, 1, 1)


def _item(dia, nubes, bbox=(-1, -1, 2, 2), **props):
    return {"id": f"{dia}-{nubes}", "bbox": list(bbox),
            "properties": {"datetime": f"2024-01-{dia:02d}T10:00:00Z", "eo:cloud_cover": nubes, **props}}


def _buscar(monkeypatch, items, **kw):
    monkeypatch.setattr(red, "post_json", lambda url, cuerpo, timeout=60: {"features": items})
    return sentinel.buscar(BBOX, "2024-01-01", "2024-01-31", **kw)


def test_buscar_filtra_y_dedupe(monkeypatch):
    items = [_item(1, 10), _item(1, 5), _item(2, 1, bbox=(0.5, 0, 2, 2))] + [_item(d, 3) for d in range(3, 11)]
    r = _buscar(monkeypatch, items, n=20)
    assert [i["properties"]["datetime"][8:10] for i in r] == [f"{d:02d}" for d in (1, *range(3, 11))]
    assert r[0]["properties"]["eo:cloud_cover"] == 5  # gana la menos nublada


def test_buscar_muestrea(monkeypatch):
    items = [_item(d, 3) for d in range(1, 11)]
    assert len(_buscar(monkeypatch, items, n=3)) == 3
    r = _buscar(monkeypatch, items, n=1)
    assert len(r) == 1


def test_indices():
    e = {"nir": .4, "red": .1, "green": .2, "blue": .05, "swir16": .2, "swir22": .1}
    i = sentinel.indices(e)
    assert i["ndvi"] == pytest.approx(0.6)
    assert i["ndwi"] == pytest.approx(-1 / 3)
    assert i["ndmi"] == pytest.approx(1 / 3)
    assert i["nbr"] == pytest.approx(0.6)
    assert i["arcillas"] == pytest.approx(2)
    assert i["oxido_hierro"] == pytest.approx(2)


def test_leer_banda(tmp_path):
    datos = np.full((10, 10), 1000, np.uint16)
    datos[:, 5:] = 3000
    ruta = tmp_path / "b.tif"
    with rasterio.open(ruta, "w", driver="GTiff", height=10, width=10, count=1, dtype="uint16",
                       crs="EPSG:4326", transform=from_bounds(0, 0, 1, 1, 10, 10)) as ds:
        ds.write(datos, 1)
    a = sentinel.leer_banda(str(ruta), BBOX, px=10)
    assert a.shape == (10, 10) and a.mean() == pytest.approx(2000)
    b = sentinel.leer_banda(str(ruta), (0, 0, 0.5, 1), px=4)  # mitad izquierda
    assert b.shape == (4, 4) and b.mean() == pytest.approx(1000)


def _espectro(monkeypatch, boa):
    scl = np.array([[4, 4], [9, 9]])           # mitad válida, mitad nube
    dn = np.array([[3000, 3000], [9000, 9000]])  # las nubes no deben contar
    monkeypatch.setattr(sentinel, "leer_banda", lambda href, bbox, px, rem=None: scl if href == "scl" else dn)
    banda = {"href": "x", "raster:bands": [{"scale": 1e-4, "offset": -0.1}]}
    item = {"properties": {"earthsearch:boa_offset_applied": boa},
            "assets": {"scl": {"href": "scl"}, **{b: banda for b in sentinel.BANDAS}}}
    return sentinel.espectro(item, BBOX, px=2)


def test_espectro_offset_aplicado(monkeypatch):
    e = _espectro(monkeypatch, True)
    assert e["validos"] == 0.5
    assert e["red"] == pytest.approx(0.3)  # sin offset extra


def test_espectro_offset_no_aplicado(monkeypatch):
    assert _espectro(monkeypatch, False)["red"] == pytest.approx(0.2)  # 0.3 - 0.1
