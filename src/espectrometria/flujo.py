"""Flujos completos (descarga → análisis → gráficas → CSV), compartidos por la terminal y la web."""
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analisis, atmosfera as atm, sentinel, viz
from . import epic as epic_api

VALIDOS_MIN = 0.05  # escenas con menos del 5 % de píxeles útiles dan medias poco fiables


def _csv(destino, filas):
    with open(destino, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def _rango(desde, hasta):
    if desde and hasta and desde > hasta:
        raise ValueError(f"«Desde» ({desde}) es posterior a «hasta» ({hasta}).")


def _dia(iso, dias):
    return (date.fromisoformat(iso) + timedelta(days=dias)).isoformat()


def rango_epic(desde, hasta, dias, ultima):
    """Fechas efectivas. dias recorta el rango por el final (últimos N días hasta «hasta»).
    Sin desde ni dias: 3 días. Con desde y sin dias: el rango entero."""
    hasta = hasta or ultima
    _rango(desde, hasta)
    if dias:
        inicio = _dia(hasta, -(dias - 1))
        desde = max(desde, inicio) if desde else inicio
    return desde or _dia(hasta, -2), hasta


def epic(desde=None, hasta=None, dias=None, por_dia=4, datos=Path("datos"), salida=Path("salidas"), aviso=print):
    """Baja tomas EPIC, las clasifica y genera hoja, serie y CSV. Devuelve las tomas analizadas."""
    if por_dia < 1 or (dias is not None and dias < 1):
        raise ValueError("Los días y las tomas por día tienen que ser 1 o más.")
    fechas = epic_api.disponibles()
    desde, hasta = rango_epic(desde, hasta, dias, fechas[-1])
    tomas = []
    for d in (d for d in fechas if desde <= d <= hasta):
        for t in epic_api.muestrear(epic_api.metadatos(d), por_dia):
            ruta = epic_api.descargar(t, Path(datos) / "epic")
            r = analisis.clasificar_epic(ruta)
            c = t["centroid_coordinates"]
            tomas.append({"ruta": ruta, "toma": t, "fecha": t["date"], "lat": c["lat"], "lon": c["lon"],
                          **{k: r[k] for k in analisis.CLASES}})
            aviso(t["date"], {k: f"{r[k]:.0%}" for k in analisis.CLASES})
    if not tomas:
        raise ValueError(f"Sin imágenes EPIC entre {desde} y {hasta} (la última disponible es del {fechas[-1]}).")
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    viz.hoja_epic([(x["ruta"], x["toma"]) for x in tomas], salida / "epic_hoja.png")
    viz.serie_epic([(datetime.fromisoformat(x["fecha"]), x) for x in tomas], salida / "epic_serie.png")
    _csv(salida / "epic.csv", [{k: x[k] for k in ("fecha", "lat", "lon", *analisis.CLASES)} for x in tomas])
    return {"desde": desde, "hasta": hasta, "tomas": tomas}


def _zona(zona, bbox):
    """(nombre, bbox) a partir de una zona predefinida o de un bbox propio (validado)."""
    if bbox:
        bbox = sentinel.validar_bbox(bbox)
        return (zona if zona in sentinel.ZONAS and sentinel.ZONAS[zona] == bbox else "bbox"), bbox
    if zona not in sentinel.ZONAS:
        raise ValueError(f"Zona desconocida: {zona}. Opciones: {', '.join(sorted(sentinel.ZONAS))}.")
    return zona, sentinel.ZONAS[zona]


def sentinel_zona(zona=None, bbox=None, desde=None, hasta=None, nubes=20, n=6, salida=Path("salidas"), aviso=print):
    """Espectro e índices Sentinel-2 por fecha para una zona o bbox. Genera PNG y CSV."""
    nombre, bbox = _zona(zona, bbox)
    hasta = hasta or date.today().isoformat()
    desde = desde or _dia(hasta, -365)
    _rango(desde, hasta)
    filas, avisos = [], []
    for it in sentinel.buscar(bbox, desde, hasta, nubes, n):
        dia = it["properties"]["datetime"][:10]
        try:
            e = sentinel.espectro(it, bbox)
        except OSError as err:  # un COG caído no debe tirar las demás fechas
            avisos.append(f"{dia}: no se pudo leer la escena ({err}).")
            continue
        if not e["validos"] >= VALIDOS_MIN:
            avisos.append(f"{dia}: descartada, solo {e['validos']:.0%} de píxeles sin nubes ni sombras.")
            continue
        ind = sentinel.indices(e)
        filas.append({"fecha": dia, "escena": it["id"], "espectro": e, "indices": ind})
        aviso(dia, {k: round(v, 3) for k, v in ind.items()})
    for a in avisos:
        aviso(a)
    if not filas:
        raise ValueError("Ninguna escena utilizable: " + " ".join(avisos))
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    viz.espectros([(f["fecha"], f["espectro"]) for f in filas], nombre, salida / f"{nombre}_espectros.png")
    _csv(salida / f"{nombre}.csv", [{"fecha": f["fecha"], "escena": f["escena"],
                                     **{k: round(v, 4) for k, v in {**f["espectro"], **f["indices"]}.items()}}
                                    for f in filas])
    return {"nombre": nombre, "bbox": bbox, "desde": desde, "hasta": hasta, "filas": filas, "avisos": avisos}


def atmosfera(zona=None, bbox=None, desde=None, hasta=None, salida=Path("salidas"), aviso=print):
    """Gases y aerosoles en el centro de la zona (CAMS) + tendencia global (NOAA). Genera PNG y CSV."""
    nombre, (w, s, e, n) = _zona(zona, bbox)
    lat, lon = round((s + n) / 2, 4), round((w + e) / 2, 4)
    hasta = hasta or date.today().isoformat()
    desde = desde or _dia(hasta, -29)
    _rango(desde, hasta)
    if (date.fromisoformat(hasta) - date.fromisoformat(desde)).days > 92:
        raise ValueError("Atmósfera: máximo 92 días por consulta.")
    diario = atm.local(lat, lon, desde, hasta)
    if not diario:
        raise ValueError(f"El modelo CAMS no tiene datos para {lat}, {lon} entre {desde} y {hasta}.")
    globales = {g: atm.tendencia_global(g) for g in atm.GLOBALES}
    resumen = {}
    for v in atm.LOCALES:
        xs = [d[v] for d in diario.values() if v in d]
        resumen[v] = sum(xs) / len(xs) if xs else float("nan")
    ultimo = {g: s[-1] for g, s in globales.items() if s}
    aviso(f"{nombre} ({lat}, {lon}) {desde}..{hasta}: CO₂ medio {resumen['carbon_dioxide']:.1f} ppm")
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    viz.atmosfera(diario, globales, nombre, salida / f"{nombre}_atmosfera.png")
    _csv(salida / f"{nombre}_atmosfera.csv",
         [{"fecha": d, **{v: round(x[v], 3) if v in x else "" for v in atm.LOCALES}} for d, x in diario.items()])
    return {"nombre": nombre, "lat": lat, "lon": lon, "desde": desde, "hasta": hasta,
            "resumen": resumen, "ultimo": ultimo}
