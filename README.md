# espectrometria

Herramienta de línea de comandos en Python que descarga imágenes públicas de la Tierra y extrae información sobre su composición. Usa dos fuentes que se complementan: las fotos del disco completo del planeta que toma la cámara EPIC del satélite DSCOVR, y la reflectancia real en 11 bandas del satélite Sentinel-2. Ninguna requiere clave de API ni cuenta.

Para recorrer el código función por función, con la ciencia que hay detrás, lee [docs/TOUR.md](docs/TOUR.md).

![Hoja de contacto EPIC: la Tierra a distintas horas del día](docs/img/epic_hoja.png)

## Contenido

- [Por qué dos fuentes](#por-qué-dos-fuentes)
- [Instalación](#instalación)
- [Uso](#uso)
- [Qué significa cada índice](#qué-significa-cada-índice)
- [Resultados de ejemplo](#resultados-de-ejemplo)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Limitaciones](#limitaciones)
- [Siguientes pasos](#siguientes-pasos)

## Por qué dos fuentes

**EPIC (DSCOVR).** La cámara EPIC está en el punto de Lagrange L1, a unos 1,5 millones de km de la Tierra, siempre mirando el lado iluminado. Toma unas 13 fotos al día del disco completo, así que a lo largo de la jornada se ve girar el planeta: es la fuente de "todos los ángulos". Pero la API pública (`https://epic.gsfc.nasa.gov`) solo entrega imágenes RGB ya procesadas. Las 10 bandas reales del instrumento (317 a 780 nm, producto L1B) requieren una cuenta de Earthdata y no se usan aquí.

Consecuencia honesta: el análisis de EPIC en este proyecto **no es espectroscopía**. Es una clasificación heurística por color (nubes/hielo, océano, vegetación, suelo) con umbrales aproximados. Sirve para ver tendencias (cuánta nube hay en el disco), no para medir composición.

**Sentinel-2 L2A.** Para el análisis espectral de verdad se usa Sentinel-2 a través del catálogo STAC Earth Search (`https://earth-search.aws.element84.com/v1`). Los datos son COGs (GeoTIFF en la nube) públicos en AWS, con reflectancia de superficie ya corregida de la atmósfera, en 11 bandas entre 443 y 2190 nm. De ahí salen la firma espectral de una zona por fecha y seis índices (NDVI, NDWI, NDMI, NBR, arcillas, óxido de hierro).

| | EPIC | Sentinel-2 L2A |
|---|---|---|
| Cobertura | Disco completo, ~13 tomas/día | Recortes de ~10 km, revisita de unos 5 días |
| Información espectral | 3 canales RGB procesados | 11 bandas, 443-2190 nm, reflectancia de superficie |
| Resultado | % de nubes/hielo, océano, vegetación, suelo (aproximado) | Firma espectral + 6 índices (cuantitativo) |
| Clave de API | No | No |

## Instalación

Requisitos: Python 3.14 o superior y [uv](https://docs.astral.sh/uv/). Las dependencias son `numpy`, `pillow`, `matplotlib`, `rasterio` (trae GDAL en su rueda binaria), `requests` y `flask`.

```bash
git clone https://github.com/MichiTron/espectrometria.git
cd espectrometria
uv sync
```

`uv sync` crea `.venv/` e instala el paquete y las dependencias de desarrollo (`pytest`).

## Uso

### Interfaz web

```
uv run espectrometria web
```

Abre http://127.0.0.1:5000 (`--puerto` para cambiarlo). La página tiene un formulario para EPIC y otro para Sentinel-2. En EPIC, un deslizador recorre las tomas: la Tierra gira y la composición de cada foto se actualiza. En Sentinel-2 se ven la gráfica de firmas espectrales y la tabla de índices. La web y la terminal usan el mismo código (`flujo.py`), así que dan los mismos resultados y escriben en las mismas carpetas.

### Terminal

El comando es `espectrometria` (se ejecuta con `uv run`). Opciones globales, antes del subcomando:

| Opción | Por defecto | Qué hace |
|---|---|---|
| `--datos RUTA` | `datos` | Carpeta de caché de descargas (EPIC) |
| `--salida RUTA` | `salidas` | Carpeta de PNG y CSV generados |

### EPIC: el planeta entero

```bash
uv run espectrometria epic --dias 3 --por-dia 4
```

| Opción | Por defecto | Significado |
|---|---|---|
| `--hasta AAAA-MM-DD` | último día disponible | Fin del rango |
| `--desde AAAA-MM-DD` | `hasta` menos `dias-1` días | Inicio del rango |
| `--dias N` | 3 | Días hacia atrás desde `--hasta` (se ignora si das `--desde`) |
| `--por-dia N` | 4 | Tomas por día, repartidas uniformemente (cada una con un ángulo distinto) |

Salidas en `salidas/`: `epic_hoja.png` (cuadrícula de imágenes con fecha y coordenadas del centro), `epic_serie.png` (composición del disco en el tiempo) y `epic.csv`.

### Sentinel-2: espectro real de una zona

```bash
uv run espectrometria sentinel --zona amazonas
uv run espectrometria sentinel --zona uyuni --desde 2025-06-01 --hasta 2026-02-01 --n 8
uv run espectrometria sentinel --bbox -69.2,-24.1,-69.1,-24.0 --nubes 10
```

| Opción | Por defecto | Significado |
|---|---|---|
| `--zona` | (obligatoria, o `--bbox`) | `amazonas`, `sahara`, `atacama` o `uyuni` |
| `--bbox O,S,E,N` | (alternativa a `--zona`) | Recuadro en grados, oeste,sur,este,norte |
| `--hasta` | hoy | Fin del rango |
| `--desde` | `hasta` menos 365 días | Inicio del rango |
| `--nubes` | 20 | Nubosidad máxima de la escena, en % |
| `--n` | 6 | Número de fechas a comparar, repartidas en el tiempo |

Salidas: `<zona>_espectros.png` (o `bbox_espectros.png`) y `<zona>.csv` con reflectancia por banda, fracción de píxeles válidos e índices por fecha.

![Firma espectral del Amazonas por fecha, e índices en el tiempo](docs/img/amazonas_espectros.png)

La primera ejecución descarga los datos y tarda; EPIC deja las imágenes en `datos/epic/` y las siguientes ejecuciones las reutilizan. Sentinel-2 no se guarda en caché: cada ejecución vuelve a leer los recortes por HTTP (es poco volumen, ver el [tour](docs/TOUR.md)).

## Qué significa cada índice

Todos salen de la reflectancia media de los píxeles válidos del recuadro (`sentinel.py`). Los cinco primeros son diferencias normalizadas `(A - B) / (A + B)`, con rango teórico de -1 a 1.

| Índice | Fórmula | Rango típico | Lectura física |
|---|---|---|---|
| NDVI | (NIR - rojo) / (NIR + rojo) | 0,05 a 0,9 | Vegetación verde. La clorofila absorbe el rojo y la estructura de la hoja refleja el NIR. Selva densa: ~0,84. Suelo desnudo: 0,05-0,2. |
| NDWI | (verde - NIR) / (verde + NIR) | -0,5 a 0,5 | Agua superficial. El agua refleja algo de verde y absorbe casi todo el NIR. Positivo: agua; negativo: tierra y vegetación. |
| NDMI | (NIR - SWIR1) / (NIR + SWIR1) | -0,3 a 0,6 | Humedad de la vegetación. El agua líquida de las hojas absorbe en el SWIR 1610 nm. Alto: follaje con agua; bajo: seco. |
| NBR | (NIR - SWIR2) / (NIR + SWIR2) | -0,5 a 0,8 | Quemado y suelo. Vegetación sana: alto. Superficie quemada o suelo mineral: bajo o negativo. |
| Arcillas | SWIR1 / SWIR2 | ~1 a 1,5 | Cociente, no diferencia normalizada. Mayor que 1 indica minerales con hidroxilo (arcillas) que absorben cerca de 2200 nm. Solo interpretable en suelo desnudo: en vegetación el agua de las hojas hunde el SWIR2 y el cociente sube a ~2,4 sin que haya arcillas. |
| Óxido de hierro | rojo / azul | ~1 a 5 | Cociente. Mayor que 1 indica suelos con óxidos de hierro, que absorben azul y reflejan rojo. Arena del Sahara: ~3,5 en este proyecto. |

Los rangos "típicos" son órdenes de magnitud de lo que se ve en la práctica, no límites. Los índices dependen de la zona y la estación.

## Resultados de ejemplo

Valores medidos con este código:

- **Amazonas**: NDVI ≈ 0,84 y NDMI ≈ 0,3, selva densa y húmeda; en noviembre el NDVI baja a 0,74.
- **Sahara**: NDVI ≈ 0,09, NDMI ≈ -0,12 y óxido de hierro ≈ 3,5, arena con óxidos de hierro, seca y sin vegetación, estable todo el año.
- **Salar de Uyuni**: el 2026-01-02 el NDWI sale positivo (salar inundado en la temporada de lluvias); en julio ronda -0,03, salar seco.
- **EPIC, 2026-12-17**: aproximadamente 40-45 % del disco con nubes, 50-57 % océano.

## Estructura del proyecto

```
espectrometria/
├── pyproject.toml            # metadatos, dependencias, comando `espectrometria`
├── uv.lock
├── src/espectrometria/
│   ├── __init__.py           # expone main()
│   ├── cli.py                # argparse: subcomandos epic, sentinel y web
│   ├── flujo.py              # descarga → análisis → gráficas → CSV (lo usan cli y web)
│   ├── web.py                # app Flask
│   ├── templates/index.html  # página única de la web
│   ├── red.py                # HTTP con requests (sesión compartida y reintentos)
│   ├── epic.py               # cliente EPIC: fechas, metadatos, descarga
│   ├── analisis.py           # clasificación por color de imágenes EPIC
│   ├── sentinel.py           # STAC, lectura de COG, espectro, índices
│   └── viz.py                # gráficas (matplotlib)
├── tests/                    # pytest offline (datos sintéticos)
├── docs/
│   ├── TOUR.md               # recorrido guiado por el código
│   └── img/                  # imágenes del README
├── datos/                    # caché de descargas (se genera)
└── salidas/                  # PNG y CSV (se genera)
```

## Limitaciones

- **EPIC no es espectroscopía.** Los umbrales de color están fijados a mano. Nubes y hielo son indistinguibles en RGB, y el borde del disco (limbo) cambia el color por la atmósfera. Úsalo como indicador cualitativo.
- **Un solo recuadro por ejecución, ~10 km.** Los valores son medias espaciales de la zona. Un recuadro mixto (campo y ciudad) da un espectro mixto.
- **Resolución degradada.** Todas las bandas se remuestrean a una cuadrícula de 128×128 píxeles sobre el recuadro, unos 80 m por píxel. Es suficiente para medias de zona, no para detalle fino.
- **La nubosidad se filtra por escena, no por recuadro.** `--nubes` mira la escena entera de ~100 km; dentro del recuadro, la máscara SCL descarta los píxeles con nubes o sombras. Si quedan pocos píxeles válidos, la media es poco fiable: mira la columna `validos` del CSV.
- **Los índices se calculan sobre el espectro medio**, no píxel a píxel y luego promediados.
- **Búsqueda STAC sin paginar**: pide hasta 200 escenas. Rangos de años en zonas con muchas pasadas pueden quedarse cortos.
- **Tests offline** (`uv run pytest -q`, 14 tests en `tests/`): cubren clasificación, muestreo, caché, búsqueda STAC, índices, lectura de GeoTIFF, offset BOA y los errores de la web, con datos sintéticos. No cubren `viz.py` ni `cli.py`.
- **No es una herramienta de medición científica validada.** No se ha comparado contra datos de campo.

## Siguientes pasos

- Usar el producto EPIC L1B (10 bandas, 317-780 nm) con una cuenta Earthdata. Permitiría un análisis espectral real del disco completo (ozono, aerosoles, vegetación) en vez de la heurística RGB.
- Paginar la búsqueda STAC y guardar en caché los recortes de Sentinel-2.
- Calcular índices por píxel y generar mapas, no solo medias de zona.
- Más zonas predefinidas y lectura de recuadros desde un archivo.
