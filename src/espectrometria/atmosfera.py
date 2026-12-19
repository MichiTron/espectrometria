"""Composición de la atmósfera. No sale de las imágenes: el CO₂ necesita espectrometría de alta
resolución en 1,6 y 2,0 µm (satélites como OCO-2), que ni EPIC ni Sentinel-2 tienen.

- Global: medias mensuales medidas por NOAA GML (red mundial de estaciones), CO₂, CH₄ y N₂O.
- Local: modelo CAMS de Copernicus vía Open-Meteo, por coordenada y hora. Es una estimación de modelo.
"""
from collections import defaultdict

from . import red

NOAA = "https://gml.noaa.gov/webdata/ccgg/trends/{g}/{g}_mm_gl.txt"
GLOBALES = {"co2": "ppm", "ch4": "ppb", "n2o": "ppb"}

OPEN_METEO = "https://air-quality-api.open-meteo.com/v1/air-quality"
LOCALES = {  # variable de Open-Meteo -> (nombre, unidad)
    "carbon_dioxide": ("CO₂", "ppm"),
    "methane": ("CH₄ metano", "µg/m³"),
    "carbon_monoxide": ("CO monóxido de carbono", "µg/m³"),
    "nitrogen_dioxide": ("NO₂ dióxido de nitrógeno", "µg/m³"),
    "ozone": ("O₃ ozono", "µg/m³"),
    "sulphur_dioxide": ("SO₂ dióxido de azufre", "µg/m³"),
    "aerosol_optical_depth": ("aerosoles (espesor óptico)", ""),
    "dust": ("polvo", "µg/m³"),
}


def tendencia_global(gas, desde_anio=2015):
    """[(“AAAA-MM”, valor)] de la media global mensual de NOAA para co2, ch4 o n2o."""
    serie = []
    for linea in red.get(NOAA.format(g=gas)).decode().splitlines():
        p = linea.split()
        if not p or linea.startswith("#"):
            continue
        anio, mes, valor = int(p[0]), int(p[1]), float(p[3])
        if anio >= desde_anio and valor > 0:  # NOAA marca los huecos con -9.99
            serie.append((f"{anio}-{mes:02d}", valor))
    return serie


def local(lat, lon, desde, hasta):
    """{“AAAA-MM-DD”: {variable: media diaria}} del modelo CAMS en ese punto."""
    h = red.get_json(OPEN_METEO, params={"latitude": lat, "longitude": lon, "hourly": ",".join(LOCALES),
                                         "start_date": desde, "end_date": hasta})["hourly"]
    dias = defaultdict(lambda: defaultdict(list))
    for i, t in enumerate(h["time"]):
        for v in LOCALES:
            col = h.get(v) or []  # la API puede omitir una variable o dar huecos (None)
            x = col[i] if i < len(col) else None
            if x is not None:
                dias[t[:10]][v].append(x)
    return {d: {v: sum(xs) / len(xs) for v, xs in vs.items()} for d, vs in sorted(dias.items())}
