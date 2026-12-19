"""Interfaz web (Flask). Convive con la terminal: ambas llaman a `flujo`."""
import math
import threading
import time
from datetime import date
from pathlib import Path

import requests
from flask import Flask, render_template, request, send_from_directory, url_for

from . import analisis, atmosfera, flujo, sentinel

EXPLICA = {
    "ndvi": "Vegetación: la clorofila absorbe el rojo y la hoja refleja el infrarrojo cercano. Selva ≈ 0,8; desierto ≈ 0,1.",
    "ndwi": "Agua superficial: positivo sobre agua, negativo sobre tierra y vegetación.",
    "ndmi": "Humedad de la vegetación: el agua de las hojas absorbe en el SWIR de 1610 nm.",
    "nbr": "Vegetación sana (alto) frente a suelo mineral o quemado (bajo).",
    "arcillas": "SWIR1/SWIR2 > 1: minerales con hidroxilo. Solo interpretable en suelo desnudo.",
    "oxido_hierro": "Rojo/azul > 1: suelos con óxidos de hierro (el Fe³⁺ absorbe el azul).",
}
DIAS_MAX = 15


def _fecha(nombre):
    v = request.args.get(nombre)
    if not v:
        return None
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"Fecha «{v}» no válida: usa AAAA-MM-DD.")
    return v


def _entero(nombre, defecto, minimo, maximo):
    return min(max(request.args.get(nombre, defecto, type=int), minimo), maximo)


def _zona_y_bbox():
    """La zona da nombre; los 4 campos (rellenos por la zona o a mano) mandan si están completos."""
    campos = [request.args.get(k, "").strip() for k in ("oeste", "sur", "este", "norte")]
    zona = request.args.get("zona") or None
    if not any(campos):
        return zona, None
    if not all(campos):
        raise ValueError("Rellena los cuatro límites del recuadro (oeste, sur, este, norte) o elige una zona.")
    try:
        return zona, tuple(float(c) for c in campos)
    except ValueError:
        raise ValueError("Los límites del recuadro tienen que ser números en grados, p. ej. -74.1.")


def crear_app(datos="datos", salida="salidas"):
    datos, salida = Path(datos).resolve(), Path(salida).resolve()
    app = Flask(__name__)
    candado = threading.Lock()  # matplotlib (pyplot) y los archivos de salidas/ no admiten dos análisis a la vez
    base = {"zonas": sentinel.ZONAS, "explica": EXPLICA, "dias_max": DIAS_MAX,
            "lado_max": sentinel.LADO_MAX, "locales": atmosfera.LOCALES}
    mudo = lambda *a: None  # noqa: E731

    def pagina(codigo=200, **kw):
        return render_template("index.html", **base, a=request.args, hoy=date.today().isoformat(), **kw), codigo

    def ejecutar(f, *args):
        """Corre un flujo con el candado; los fallos se muestran en la página en vez de dar un 500."""
        try:
            with candado:
                return f(*args), None
        except sentinel.SinEscenas as e:
            sug = math.ceil(e.nubes_min) if e.nubes_min is not None else None
            return None, pagina(400, error=str(e), nubes_sugeridas=sug)
        except requests.RequestException as e:  # antes que OSError: también lo es
            return None, pagina(502, error=f"No se pudo contactar con el servidor de datos; reintenta en un momento. ({e.__class__.__name__})")
        except (ValueError, OSError) as e:
            return None, pagina(400, error=str(e))

    @app.get("/")
    def inicio():
        return pagina()

    @app.get("/epic")
    def ver_epic():
        try:
            args = (_fecha("desde"), _fecha("hasta"), _entero("dias", 3, 1, DIAS_MAX), _entero("por_dia", 4, 1, 13))
        except ValueError as e:
            return pagina(400, error=str(e))
        r, fallo = ejecutar(flujo.epic, *args, datos, salida, mudo)
        if fallo:
            return fallo
        frames = [{
            "src": url_for("archivo_datos", p=Path(x["ruta"]).resolve().relative_to(datos).as_posix()),
            "fecha": x["fecha"], "lat": round(x["lat"], 1), "lon": round(x["lon"], 1),
            "clases": {k: round(x[k], 4) for k in analisis.CLASES},
        } for x in r["tomas"]]
        return pagina(vista="epic", r=r, frames=frames, t=int(time.time()))

    @app.get("/sentinel")
    def ver_sentinel():
        try:
            zona, bbox = _zona_y_bbox()
            args = (zona, bbox, _fecha("desde"), _fecha("hasta"), _entero("nubes", 20, 0, 100), _entero("n", 6, 1, 12))
        except ValueError as e:
            return pagina(400, error=str(e))
        r, fallo = ejecutar(flujo.sentinel_zona, *args, salida, mudo)
        return fallo or pagina(vista="sentinel", r=r, t=int(time.time()))

    @app.get("/atmosfera")
    def ver_atmosfera():
        try:
            zona, bbox = _zona_y_bbox()
            args = (zona, bbox, _fecha("desde"), _fecha("hasta"))
        except ValueError as e:
            return pagina(400, error=str(e))
        r, fallo = ejecutar(flujo.atmosfera, *args, salida, mudo)
        return fallo or pagina(vista="atmosfera", r=r, t=int(time.time()))

    @app.get("/datos/<path:p>")
    def archivo_datos(p):
        return send_from_directory(datos, p)

    @app.get("/salidas/<path:p>")
    def archivo_salida(p):
        return send_from_directory(salida, p)

    return app
