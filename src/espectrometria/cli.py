"""Línea de comandos: `espectrometria epic|sentinel|atmosfera|web ...`."""
import argparse
import math
import sys
from pathlib import Path

from . import flujo, sentinel


def _bbox(texto):
    try:
        return tuple(float(v) for v in texto.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("usa 4 números: oeste,sur,este,norte")


def _ejecutar(f, *args):
    try:
        f(*args)
    except sentinel.SinEscenas as e:
        sug = f" Prueba --nubes {math.ceil(e.nubes_min)}." if e.nubes_min is not None else ""
        raise SystemExit(f"{e}{sug}")
    except (ValueError, OSError) as e:  # OSError incluye los fallos de red
        raise SystemExit(f"Error: {e}")


def cmd_epic(a):
    _ejecutar(flujo.epic, a.desde, a.hasta, a.dias, a.por_dia, a.datos, a.salida)
    print(f"-> {a.salida}")


def cmd_sentinel(a):
    _ejecutar(flujo.sentinel_zona, a.zona, a.bbox, a.desde, a.hasta, a.nubes, a.n, a.salida)
    print(f"-> {a.salida}")


def cmd_atmosfera(a):
    _ejecutar(flujo.atmosfera, a.zona, a.bbox, a.desde, a.hasta, a.salida)
    print(f"-> {a.salida}")


def cmd_web(a):
    from .web import crear_app

    print(f"Abre http://127.0.0.1:{a.puerto}")
    crear_app(a.datos, a.salida).run(host="127.0.0.1", port=a.puerto)


def _zona_args(p):
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--zona", choices=sorted(sentinel.ZONAS))
    g.add_argument("--bbox", type=_bbox, help="oeste,sur,este,norte en grados (máx. 0.5° por lado)")
    p.add_argument("--desde"), p.add_argument("--hasta")


def main():
    for flujo_salida in (sys.stdout, sys.stderr):  # la consola de Windows (cp1252) no tiene «₂»: sustituir, no caer
        flujo_salida.reconfigure(errors="replace")
    p = argparse.ArgumentParser(prog="espectrometria")
    p.add_argument("--datos", type=Path, default=Path("datos"), help="caché de descargas")
    p.add_argument("--salida", type=Path, default=Path("salidas"))
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("epic", help="disco completo (RGB, DSCOVR/EPIC)")
    e.add_argument("--desde"), e.add_argument("--hasta")
    e.add_argument("--dias", type=int, help="últimos N días hasta --hasta (def. 3 sin --desde; con --desde, todo el rango)")
    e.add_argument("--por-dia", type=int, default=4, help="tomas por día (ángulos distintos)")
    e.set_defaults(f=cmd_epic)
    s = sub.add_parser("sentinel", help="espectro real por banda (Sentinel-2 L2A)")
    _zona_args(s)
    s.add_argument("--nubes", type=float, default=20, help="%% máx. de nubes")
    s.add_argument("--n", type=int, default=6, help="fechas a comparar")
    s.set_defaults(f=cmd_sentinel)
    at = sub.add_parser("atmosfera", help="CO₂ y otros gases: modelo CAMS en la zona + medias globales NOAA")
    _zona_args(at)
    at.set_defaults(f=cmd_atmosfera)
    w = sub.add_parser("web", help="interfaz en el navegador (Flask)")
    w.add_argument("--puerto", type=int, default=5000)
    w.set_defaults(f=cmd_web)
    a = p.parse_args()
    a.f(a)
