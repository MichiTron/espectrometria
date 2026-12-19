"""Interfaz web (Flask). Convive con la terminal: ambas llaman a `flujo`."""
import time
from datetime import date
from pathlib import Path

from flask import Flask, render_template, request, send_from_directory, url_for

from . import analisis, flujo, sentinel

EXPLICA = {
    "ndvi": "Vegetación: la clorofila absorbe el rojo y la hoja refleja el infrarrojo cercano. Selva ≈ 0,8; desierto ≈ 0,1.",
    "ndwi": "Agua superficial: positivo sobre agua, negativo sobre tierra y vegetación.",
    "ndmi": "Humedad de la vegetación: el agua de las hojas absorbe en el SWIR de 1610 nm.",
    "nbr": "Vegetación sana (alto) frente a suelo mineral o quemado (bajo).",
    "arcillas": "SWIR1/SWIR2 > 1: minerales con hidroxilo. Solo interpretable en suelo desnudo.",
    "oxido_hierro": "Rojo/azul > 1: suelos con óxidos de hierro (el Fe³⁺ absorbe el azul).",
}


def _fecha(v):
    if not v:
        return None
    date.fromisoformat(v)  # ValueError si no es AAAA-MM-DD
    return v


def _bbox(texto):
    try:
        w, s, e, n = (float(x) for x in texto.split(","))
    except ValueError:
        raise ValueError(f"bbox «{texto}» no válido: escribe 4 números, p. ej. -74.1,4.6,-74.0,4.7, o déjalo vacío para usar la zona.")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("bbox inválido: usa oeste,sur,este,norte en grados con oeste<este y sur<norte.")
    return w, s, e, n


def _entero(nombre, defecto, minimo, maximo):
    return min(max(request.args.get(nombre, defecto, type=int), minimo), maximo)


def crear_app(datos="datos", salida="salidas"):
    datos, salida = Path(datos).resolve(), Path(salida).resolve()
    app = Flask(__name__)
    base = {"zonas": sorted(sentinel.ZONAS), "explica": EXPLICA}
    mudo = lambda *a: None  # noqa: E731

    def pagina(codigo=200, **kw):
        return render_template("index.html", **base, **kw), codigo

    @app.get("/")
    def inicio():
        return pagina(vista=None)

    @app.get("/epic")
    def ver_epic():
        try:
            desde, hasta = _fecha(request.args.get("desde")), _fecha(request.args.get("hasta"))
            if desde and (date.fromisoformat(hasta or date.today().isoformat()) - date.fromisoformat(desde)).days > 15:
                raise ValueError("Rango EPIC máximo: 15 días (cada día son varias imágenes de ~1 MB).")
            r = flujo.epic(desde, hasta,
                           _entero("dias", 3, 1, 15), _entero("por_dia", 4, 1, 13), datos, salida, mudo)
        except (ValueError, OSError) as e:  # OSError cubre fallos de red
            return pagina(400, vista=None, error=str(e))
        frames = [{
            "src": url_for("archivo_datos", p=Path(x["ruta"]).resolve().relative_to(datos).as_posix()),
            "fecha": x["fecha"], "lat": round(x["lat"], 1), "lon": round(x["lon"], 1),
            "clases": {k: round(x[k], 4) for k in analisis.CLASES},
        } for x in r["tomas"]]
        return pagina(vista="epic", r=r, frames=frames, t=int(time.time()))

    @app.get("/sentinel")
    def ver_sentinel():
        try:
            zona = request.args.get("zona") or None
            bbox = _bbox(request.args["bbox"]) if request.args.get("bbox") else None
            if not bbox and zona not in sentinel.ZONAS:
                raise ValueError("Elige una zona o escribe un bbox.")
            r = flujo.sentinel_zona(None if bbox else zona, bbox, _fecha(request.args.get("desde")),
                                    _fecha(request.args.get("hasta")), _entero("nubes", 20, 0, 100),
                                    _entero("n", 6, 1, 12), salida, mudo)
        except (ValueError, OSError) as e:
            return pagina(400, vista=None, error=str(e))
        return pagina(vista="sentinel", r=r, t=int(time.time()))

    @app.get("/datos/<path:p>")
    def archivo_datos(p):
        return send_from_directory(datos, p)

    @app.get("/salidas/<path:p>")
    def archivo_salida(p):
        return send_from_directory(salida, p)

    return app
