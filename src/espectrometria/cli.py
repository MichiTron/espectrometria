"""Línea de comandos: `espectrometria epic ...` y `espectrometria sentinel ...`."""
import argparse
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analisis, epic, sentinel, viz


def _csv(destino, filas):
    with open(destino, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def cmd_epic(a):
    fechas = epic.disponibles()
    hasta = a.hasta or fechas[-1]
    desde = a.desde or (date.fromisoformat(hasta) - timedelta(days=a.dias - 1)).isoformat()
    dias = [d for d in fechas if desde <= d <= hasta]
    hojas, serie, tabla = [], [], []
    for d in dias:
        for t in epic.muestrear(epic.metadatos(d), a.por_dia):
            ruta = epic.descargar(t, a.datos / "epic")
            r = analisis.clasificar_epic(ruta)
            hojas.append((ruta, t))
            serie.append((datetime.fromisoformat(t["date"]), r))
            c = t["centroid_coordinates"]
            tabla.append({"fecha": t["date"], "lat": c["lat"], "lon": c["lon"],
                          **{k: round(r[k], 4) for k in analisis.CLASES}})
            print(t["date"], {k: f"{r[k]:.0%}" for k in analisis.CLASES})
    if not tabla:
        raise SystemExit(f"Sin imágenes EPIC entre {desde} y {hasta}.")
    a.salida.mkdir(parents=True, exist_ok=True)
    viz.hoja_epic(hojas, a.salida / "epic_hoja.png")
    viz.serie_epic(serie, a.salida / "epic_serie.png")
    _csv(a.salida / "epic.csv", tabla)
    print(f"-> {a.salida}")


def cmd_sentinel(a):
    bbox = tuple(float(v) for v in a.bbox.split(",")) if a.bbox else sentinel.ZONAS[a.zona]
    nombre = "bbox" if a.bbox else a.zona
    hasta = a.hasta or date.today().isoformat()
    desde = a.desde or (date.fromisoformat(hasta) - timedelta(days=365)).isoformat()
    items = sentinel.buscar(bbox, desde, hasta, a.nubes, a.n)
    if not items:
        raise SystemExit("Sin escenas Sentinel-2 con esos filtros; sube --nubes o amplía las fechas.")
    filas, tabla = [], []
    for it in items:
        dia = it["properties"]["datetime"][:10]
        e = sentinel.espectro(it, bbox)
        filas.append((dia, e))
        tabla.append({"fecha": dia, "escena": it["id"], **{k: round(v, 4) for k, v in {**e, **sentinel.indices(e)}.items()}})
        print(dia, {k: round(v, 3) for k, v in sentinel.indices(e).items()})
    a.salida.mkdir(parents=True, exist_ok=True)
    viz.espectros(filas, nombre, a.salida / f"{nombre}_espectros.png")
    _csv(a.salida / f"{nombre}.csv", tabla)
    print(f"-> {a.salida}")


def main():
    p = argparse.ArgumentParser(prog="espectrometria")
    p.add_argument("--datos", type=Path, default=Path("datos"), help="caché de descargas")
    p.add_argument("--salida", type=Path, default=Path("salidas"))
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("epic", help="disco completo (RGB, DSCOVR/EPIC)")
    e.add_argument("--desde"), e.add_argument("--hasta")
    e.add_argument("--dias", type=int, default=3, help="días hacia atrás desde --hasta (def. último disponible)")
    e.add_argument("--por-dia", type=int, default=4, help="tomas por día (ángulos distintos)")
    e.set_defaults(f=cmd_epic)
    s = sub.add_parser("sentinel", help="espectro real por banda (Sentinel-2 L2A)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--zona", choices=sorted(sentinel.ZONAS))
    g.add_argument("--bbox", help="oeste,sur,este,norte en grados")
    s.add_argument("--desde"), s.add_argument("--hasta")
    s.add_argument("--nubes", type=float, default=20, help="%% máx. de nubes")
    s.add_argument("--n", type=int, default=6, help="fechas a comparar")
    s.set_defaults(f=cmd_sentinel)
    a = p.parse_args()
    a.f(a)
