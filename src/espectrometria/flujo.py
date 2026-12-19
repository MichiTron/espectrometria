"""Flujos completos (descarga → análisis → gráficas → CSV), compartidos por la terminal y la web."""
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analisis, sentinel, viz
from . import epic as epic_api


def _csv(destino, filas):
    with open(destino, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def epic(desde=None, hasta=None, dias=3, por_dia=4, datos=Path("datos"), salida=Path("salidas"), aviso=print):
    """Baja tomas EPIC, las clasifica y genera hoja, serie y CSV. Devuelve las tomas analizadas."""
    fechas = epic_api.disponibles()
    hasta = hasta or fechas[-1]
    desde = desde or (date.fromisoformat(hasta) - timedelta(days=dias - 1)).isoformat()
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
        raise ValueError(f"Sin imágenes EPIC entre {desde} y {hasta}.")
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    viz.hoja_epic([(x["ruta"], x["toma"]) for x in tomas], salida / "epic_hoja.png")
    viz.serie_epic([(datetime.fromisoformat(x["fecha"]), x) for x in tomas], salida / "epic_serie.png")
    _csv(salida / "epic.csv", [{k: x[k] for k in ("fecha", "lat", "lon", *analisis.CLASES)} for x in tomas])
    return {"desde": desde, "hasta": hasta, "tomas": tomas}


def sentinel_zona(zona=None, bbox=None, desde=None, hasta=None, nubes=20, n=6, salida=Path("salidas"), aviso=print):
    """Espectro e índices Sentinel-2 por fecha para una zona o bbox. Genera PNG y CSV."""
    bbox = tuple(bbox) if bbox else sentinel.ZONAS[zona]
    nombre = zona or "bbox"
    hasta = hasta or date.today().isoformat()
    desde = desde or (date.fromisoformat(hasta) - timedelta(days=365)).isoformat()
    items = sentinel.buscar(bbox, desde, hasta, nubes, n)
    if not items:
        raise ValueError("Sin escenas Sentinel-2 con esos filtros; sube el máximo de nubes o amplía las fechas.")
    filas = []
    for it in items:
        e = sentinel.espectro(it, bbox)
        ind = sentinel.indices(e)
        filas.append({"fecha": it["properties"]["datetime"][:10], "escena": it["id"], "espectro": e, "indices": ind})
        aviso(filas[-1]["fecha"], {k: round(v, 3) for k, v in ind.items()})
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    viz.espectros([(f["fecha"], f["espectro"]) for f in filas], nombre, salida / f"{nombre}_espectros.png")
    _csv(salida / f"{nombre}.csv", [{"fecha": f["fecha"], "escena": f["escena"],
                                     **{k: round(v, 4) for k, v in {**f["espectro"], **f["indices"]}.items()}}
                                    for f in filas])
    return {"nombre": nombre, "bbox": bbox, "desde": desde, "hasta": hasta, "filas": filas}
