"""Sentinel-2 L2A vía Earth Search (STAC público, sin clave): reflectancia real por banda."""
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

from . import red

STAC = "https://earth-search.aws.element84.com/v1/search"
# banda -> longitud de onda central (nm)
BANDAS = {
    "coastal": 443, "blue": 490, "green": 560, "red": 665, "rededge1": 705,
    "rededge2": 740, "rededge3": 783, "nir": 842, "nir08": 865,
    "swir16": 1610, "swir22": 2190,
}
SCL_VALIDOS = (4, 5, 6, 11)  # vegetación, suelo, agua, nieve/sal (sin nubes ni sombras) los salares salen como 11

ZONAS = {  # bbox (oeste, sur, este, norte), ~10 km
    "amazonas": (-60.45, -2.60, -60.35, -2.50),   # selva densa
    "sahara": (13.00, 25.00, 13.10, 25.10),       # arena
    "atacama": (-69.20, -24.10, -69.10, -24.00),  # desierto mineral
    "uyuni": (-67.60, -20.30, -67.50, -20.20),    # salar
}


LADO_MAX = 0.5  # grados; una escena mide ~1°, un recuadro mayor casi nunca cabe entero en una


class SinEscenas(ValueError):
    """No hay escenas; nubes_min es la nubosidad de la escena menos nublada, si existe alguna."""

    def __init__(self, mensaje, nubes_min=None):
        super().__init__(mensaje)
        self.nubes_min = nubes_min


def validar_bbox(bbox):
    w, s, e, n = bbox
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("Recuadro inválido: hace falta oeste < este y sur < norte, en grados (longitud -180..180, latitud -90..90).")
    if e - w > LADO_MAX or n - s > LADO_MAX:
        raise ValueError(f"Recuadro demasiado grande ({e - w:.2f}° × {n - s:.2f}°): máximo {LADO_MAX}° por lado, porque tiene que caber en una sola escena.")
    return tuple(bbox)


def _cubren(bbox, desde, hasta, nubes_max):
    """Escenas del rango que cubren el bbox entero (con filtro de nubes si nubes_max no es None)."""
    cuerpo = {"collections": ["sentinel-2-l2a"], "bbox": list(bbox),
              "datetime": f"{desde}T00:00:00Z/{hasta}T23:59:59Z", "limit": 200}
    if nubes_max is not None:
        cuerpo["query"] = {"eo:cloud_cover": {"lte": nubes_max}}  # lte: con 0 % también entran las escenas despejadas
    features, url = [], STAC
    for _ in range(10):  # paginar: un año sobre una zona puede pasar de 200 escenas
        r = red.post_json(url, cuerpo)
        features += r["features"]
        sig = next((l for l in r.get("links", []) if l.get("rel") == "next"), None)
        if not sig:
            break
        url, cuerpo = sig["href"], (cuerpo | sig["body"]) if sig.get("merge") else sig["body"]
    w, s, e, n = bbox
    return [it for it in features
            if it["bbox"][0] <= w and it["bbox"][1] <= s and it["bbox"][2] >= e and it["bbox"][3] >= n]


def buscar(bbox, desde, hasta, nubes_max=20, n=6):
    """Hasta n escenas que cubren el bbox, repartidas en el tiempo, una por día."""
    encontradas = _cubren(bbox, desde, hasta, nubes_max)
    if not encontradas:
        todas = _cubren(bbox, desde, hasta, None)
        if not todas:
            raise SinEscenas("Ninguna escena cubre ese recuadro entero en esas fechas. Puede caer en el borde "
                             "entre dos escenas: muévelo un poco, hazlo más pequeño o amplía las fechas.")
        m = min(it["properties"]["eo:cloud_cover"] for it in todas)
        raise SinEscenas(f"No hay escenas con {nubes_max:g} % de nubes o menos. La menos nublada del periodo tiene {m:.1f} %.", m)
    por_dia = {}
    for it in encontradas:
        dia = it["properties"]["datetime"][:10]
        if dia not in por_dia or it["properties"]["eo:cloud_cover"] < por_dia[dia]["properties"]["eo:cloud_cover"]:
            por_dia[dia] = it
    items = [por_dia[d] for d in sorted(por_dia)]
    if len(items) > n:
        items = [items[round(i * (len(items) - 1) / max(n - 1, 1))] for i in range(n)]
    return items


def leer_banda(href, bbox, px=128, remuestreo=Resampling.average):
    """Recorta bbox (lon/lat) de un COG y lo devuelve como matriz px×px."""
    with rasterio.open(href) as ds:
        ventana = from_bounds(*transform_bounds("EPSG:4326", ds.crs, *bbox), transform=ds.transform)
        return ds.read(1, window=ventana, out_shape=(px, px), resampling=remuestreo,
                       boundless=True, fill_value=0)


def espectro(item, bbox, px=128):
    """Reflectancia media por banda sobre los píxeles válidos del bbox."""
    a = item["assets"]
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS="tif,TIF",
                      GDAL_HTTP_TIMEOUT=30, GDAL_HTTP_MAX_RETRY=3, GDAL_HTTP_RETRY_DELAY=1):  # sin esto una conexión parada cuelga
        ok = np.isin(leer_banda(a["scl"]["href"], bbox, px, Resampling.nearest), SCL_VALIDOS)
        out = {"validos": float(ok.mean())}
        for b in BANDAS:
            dn = leer_banda(a[b]["href"], bbox, px).astype(np.float64)
            rb = a[b].get("raster:bands", [{}])[0]
            m = ok & (dn > 0)
            if not m.any():
                out[b] = float("nan")
                continue
            # Earth Search ya restó el offset BOA (-0.1) si marca esta propiedad; el metadato de banda no lo refleja.
            off = 0 if item["properties"].get("earthsearch:boa_offset_applied") else rb.get("offset", 0)
            out[b] = float((dn[m] * rb.get("scale", 1e-4) + off).mean())
    return out


def _div(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):  # 0/0 -> nan, x/0 -> inf, sin excepción
        return float(np.float64(a) / np.float64(b))


def _nd(a, b):
    return _div(a - b, a + b)


def indices(e):
    """Índices de composición a partir de un espectro."""
    return {
        "ndvi": _nd(e["nir"], e["red"]),          # vegetación sana
        "ndwi": _nd(e["green"], e["nir"]),        # agua superficial
        "ndmi": _nd(e["nir"], e["swir16"]),       # humedad de la vegetación
        "nbr": _nd(e["nir"], e["swir22"]),        # quemado / suelo
        "arcillas": _div(e["swir16"], e["swir22"]),  # >1: minerales con hidroxilo (arcillas)
        "oxido_hierro": _div(e["red"], e["blue"]),   # >1: suelos ricos en óxidos de hierro
    }
