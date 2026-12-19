"""Línea de comandos: `espectrometria epic|sentinel|web ...`."""
import argparse
from pathlib import Path

from . import flujo, sentinel


def cmd_epic(a):
    try:
        flujo.epic(a.desde, a.hasta, a.dias, a.por_dia, a.datos, a.salida)
    except ValueError as e:
        raise SystemExit(e)
    print(f"-> {a.salida}")


def cmd_sentinel(a):
    bbox = tuple(float(v) for v in a.bbox.split(",")) if a.bbox else None
    try:
        flujo.sentinel_zona(a.zona, bbox, a.desde, a.hasta, a.nubes, a.n, a.salida)
    except ValueError as e:
        raise SystemExit(e)
    print(f"-> {a.salida}")


def cmd_web(a):
    from .web import crear_app

    print(f"Abre http://127.0.0.1:{a.puerto}")
    crear_app(a.datos, a.salida).run(host="127.0.0.1", port=a.puerto)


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
    w = sub.add_parser("web", help="interfaz en el navegador (Flask)")
    w.add_argument("--puerto", type=int, default=5000)
    w.set_defaults(f=cmd_web)
    a = p.parse_args()
    a.f(a)
