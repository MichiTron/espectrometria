import numpy as np
import pytest
from PIL import Image

from espectrometria import analisis, epic, red


def test_clasificar_epic(tmp_path):
    img = np.zeros((100, 100, 3), np.uint8)  # fondo negro
    img[:, 0:25] = (250, 250, 250)   # nube
    img[:, 25:50] = (20, 60, 200)    # océano
    img[:, 50:75] = (40, 160, 40)    # vegetación
    img[:, 75:100] = (150, 100, 60)  # suelo
    ruta = tmp_path / "t.png"
    Image.fromarray(img).save(ruta)
    r = analisis.clasificar_epic(ruta)
    for c in analisis.CLASES:
        assert r[c] == pytest.approx(0.25, abs=0.01)
    assert sum(r[c] for c in analisis.CLASES) == pytest.approx(1)


def test_muestrear():
    tomas = list(range(13))
    assert epic.muestrear(tomas, 20) == tomas
    assert epic.muestrear(tomas, 13) == tomas
    m = epic.muestrear(tomas, 4)
    assert len(m) == 4 and m[0] == 0 and m[-1] == 12
    assert epic.muestrear(tomas, 1) == [0]


def test_descargar_cache(tmp_path, monkeypatch):
    urls = []
    monkeypatch.setattr(red, "get", lambda url, timeout=60: urls.append(url) or b"img")
    toma = {"identifier": "20240315012345", "image": "epic_1b_20240315012345"}
    ruta = epic.descargar(toma, tmp_path / "c")
    assert ruta.read_bytes() == b"img"
    assert epic.descargar(toma, tmp_path / "c") == ruta
    assert urls == [f"{epic.BASE}/archive/natural/2024/03/15/jpg/epic_1b_20240315012345.jpg"]
