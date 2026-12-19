"""Cliente de la API pública EPIC (cámara del satélite DSCOVR, sin clave)."""
from pathlib import Path

from . import red

BASE = "https://epic.gsfc.nasa.gov"


def disponibles():
    """Fechas 'YYYY-MM-DD' con imágenes, ordenadas."""
    return sorted(red.get_json(f"{BASE}/api/natural/available"))


def metadatos(fecha):
    """Lista de tomas de un día (≈13): identificador, fecha, lat/lon del centro."""
    return red.get_json(f"{BASE}/api/natural/date/{fecha}")


def muestrear(tomas, n):
    """n tomas repartidas por igual en el día: ven la Tierra girar (todos los ángulos)."""
    if n >= len(tomas):
        return list(tomas)
    paso = (len(tomas) - 1) / max(n - 1, 1)
    return [tomas[round(i * paso)] for i in range(n)]


def descargar(toma, carpeta, fmt="jpg"):
    """Baja la imagen (con caché en disco) y devuelve su ruta."""
    d = toma["identifier"]
    destino = Path(carpeta) / f"{toma['image']}.{fmt}"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        url = f"{BASE}/archive/natural/{d[:4]}/{d[4:6]}/{d[6:8]}/{fmt}/{toma['image']}.{fmt}"
        parcial = destino.with_suffix(".part")  # escribir y renombrar: un corte no deja un JPG truncado en la caché
        parcial.write_bytes(red.get(url, timeout=120))
        parcial.replace(destino)
    return destino
