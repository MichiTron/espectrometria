"""Gráficas: hoja de contacto EPIC, series temporales y espectros Sentinel-2."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

from .analisis import CLASES
from .sentinel import BANDAS

_COL = {"nubes_hielo": "#c8d0d8", "oceano": "#1f5fa8", "vegetacion": "#2e8b3a", "suelo": "#b5803f"}


def hoja_epic(filas, destino, columnas=4):
    """filas: [(ruta, toma)]. Cuadrícula de imágenes con fecha y lat/lon del centro."""
    n = len(filas)
    nf = -(-n // columnas)
    fig, ejes = plt.subplots(nf, columnas, figsize=(3.2 * columnas, 3.6 * nf), squeeze=False, layout="constrained")
    for ax in ejes.flat:
        ax.axis("off")
    for ax, (ruta, t) in zip(ejes.flat, filas):
        ax.imshow(Image.open(ruta))
        c = t["centroid_coordinates"]
        ax.set_title(f"{t['date'][:16]} UTC\ncentro {c['lat']:.0f}°, {c['lon']:.0f}°", fontsize=8)
    fig.savefig(destino, dpi=110)
    plt.close(fig)


def serie_epic(filas, destino):
    """filas: [(fecha_hora, dict con una fracción por clase)]. Composición del disco en el tiempo."""
    x = [f for f, _ in filas]
    fig, ax = plt.subplots(figsize=(9, 4))
    capas = [[r[c] * 100 for _, r in filas] for c in CLASES]
    if len(x) > 1:
        ax.stackplot(x, *capas, labels=CLASES, colors=[_COL[c] for c in CLASES])
    else:  # con una sola toma el área apilada no se dibuja: barra apilada
        abajo = 0
        for c, capa in zip(CLASES, capas):
            ax.bar([x[0].strftime("%Y-%m-%d %H:%M")], capa, bottom=abajo, label=c, color=_COL[c])
            abajo += capa[0]
    ax.set_ylabel("% del disco visible")
    ax.set_ylim(0, 100)
    ax.legend(loc="upper right", fontsize=8)
    ax.set_title("EPIC: composición aproximada por color (RGB)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(destino, dpi=110)
    plt.close(fig)


def atmosfera(diario, globales, titulo, destino):
    """diario: {fecha: {variable: valor}} (CAMS); globales: {gas: [(“AAAA-MM”, valor)]} (NOAA)."""
    from datetime import datetime

    from .atmosfera import GLOBALES, LOCALES

    dias = [datetime.fromisoformat(d) for d in diario]
    fig = plt.figure(figsize=(13, 8), layout="constrained")
    g = fig.add_gridspec(3, 4)

    def serie_local(ax, v):
        nombre, unidad = LOCALES[v]
        ax.plot(dias, [diario[d].get(v, float("nan")) for d in diario], marker=".", color="#b03a2e" if v == "carbon_dioxide" else "#2c5d8a")
        ax.set_title(f"{nombre} ({unidad})" if unidad else nombre, fontsize=9)
        ax.tick_params(axis="x", labelsize=7, rotation=30)

    def serie_global(ax, gas):
        s = globales[gas]
        ax.plot([datetime(int(f[:4]), int(f[5:]), 15) for f, _ in s], [x for _, x in s], color="#333")
        ax.set_title(f"{gas.upper()} global, NOAA ({GLOBALES[gas]})", fontsize=9)
        ax.tick_params(axis="x", labelsize=7)

    serie_local(fig.add_subplot(g[0, :2]), "carbon_dioxide")
    serie_global(fig.add_subplot(g[0, 2:]), "co2")
    otras = [v for v in LOCALES if v != "carbon_dioxide"]
    for i, v in enumerate(otras):
        serie_local(fig.add_subplot(g[1 + i // 4, i % 4]), v)
    serie_global(fig.add_subplot(g[2, 3]), "ch4")
    fig.suptitle(f"{titulo}: atmósfera (local = modelo CAMS; global = mediciones NOAA)")
    fig.savefig(destino, dpi=100)
    plt.close(fig)


def espectros(filas, titulo, destino):
    """filas: [(fecha, espectro)]. Firma espectral por fecha + NDVI/arcillas en el tiempo."""
    from .sentinel import indices

    nm = list(BANDAS.values())
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
    cmap = plt.get_cmap("viridis")
    for i, (f, e) in enumerate(filas):
        a1.plot(nm, [e[b] for b in BANDAS], marker="o", ms=3, color=cmap(i / max(len(filas) - 1, 1)), label=f)
    a1.set_xlabel("longitud de onda (nm)")
    a1.set_ylabel("reflectancia")
    a1.set_title(f"{titulo}: firma espectral")
    a1.legend(fontsize=7)
    fechas = [f for f, _ in filas]
    for k in ("ndvi", "ndwi", "ndmi"):
        a2.plot(fechas, [indices(e)[k] for _, e in filas], marker="o", label=k)
    a2.set_title("índices en el tiempo")
    a2.legend(fontsize=8)
    a2.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(destino, dpi=110)
    plt.close(fig)
