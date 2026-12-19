"""Análisis de imágenes EPIC (solo RGB: clasificación aproximada por color, no espectroscopía)."""
import numpy as np
from PIL import Image

CLASES = ("nubes_hielo", "oceano", "vegetacion", "suelo")


def clasificar_epic(ruta):
    """Fracción del disco terrestre por clase + RGB medio.

    Heurística de color: nubes y hielo son indistinguibles en RGB; los umbrales son
    aproximados. Para espectro real usar `sentinel`.
    """
    a = np.asarray(Image.open(ruta).convert("RGB"), dtype=np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(2), a.min(2)
    disco = mx > 0.06  # el espacio es negro
    nube = disco & (mn > 0.45) & (mx - mn < 0.2)
    resto = disco & ~nube
    mar = resto & (b > g) & (b > r)
    veg = resto & ~mar & (g > r) & (g >= b)
    suelo = resto & ~mar & ~veg
    n = disco.sum()
    if n == 0:
        raise ValueError(f"La imagen {ruta} no tiene disco terrestre (¿negra o dañada?).")
    res = {c: float(m.sum() / n) for c, m in zip(CLASES, (nube, mar, veg, suelo))}
    res["rgb_medio"] = tuple(float(a[disco][:, i].mean()) for i in range(3))
    return res
