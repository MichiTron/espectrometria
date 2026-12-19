# Tour por el código de espectrometria

Este documento recorre el proyecto en el orden en que se ejecuta: desde que escribes `espectrometria epic` o `espectrometria sentinel` hasta que se guardan el PNG y el CSV. En cada módulo se explica qué hace, por qué está hecho así y qué ciencia hay detrás. Los enlaces apuntan a líneas concretas del código (`archivo.py#Lnn`). Son 325 líneas en total, así que se puede leer entero.

## Contenido

1. [Mapa general](#1-mapa-general)
2. [Punto de entrada: `cli.py`](#2-punto-de-entrada-clipy)
3. [Red: `red.py`](#3-red-redpy)
4. [Ruta EPIC: `epic.py` y `analisis.py`](#4-ruta-epic-epicpy-y-analisispy)
5. [Ruta Sentinel-2: `sentinel.py`](#5-ruta-sentinel-2-sentinelpy)
6. [Gráficas: `viz.py`](#6-gráficas-vizpy)
7. [Decisiones de diseño](#7-decisiones-de-diseño)

## 1. Mapa general

```mermaid
flowchart TD
    U["espectrometria epic | sentinel"] --> M["cli.main"]
    M -->|epic| CE["cli.cmd_epic"]
    M -->|sentinel| CS["cli.cmd_sentinel"]

    CE --> E1["epic.disponibles / metadatos"]
    E1 --> E2["epic.muestrear (n tomas por día)"]
    E2 --> E3["epic.descargar (JPG, caché en datos/epic)"]
    E3 --> A1["analisis.clasificar_epic (heurística de color)"]
    A1 --> V1["viz.hoja_epic / viz.serie_epic"]
    A1 --> C1["epic.csv"]

    CS --> S1["sentinel.buscar (STAC, 1 escena por día)"]
    S1 --> S2["sentinel.espectro"]
    S2 --> S3["sentinel.leer_banda (ventana de COG por HTTP)"]
    S2 --> S4["sentinel.indices"]
    S4 --> V2["viz.espectros"]
    S4 --> C2["zona.csv"]

    E1 -.-> R["red.get / get_json"]
    E3 -.-> R
    S1 -.-> R2["red.post_json"]
    S3 -.-> G["rasterio / GDAL (HTTP range requests)"]
```

Las flechas continuas son el flujo de datos; las punteadas, las dependencias de red. Hay dos caminos independientes que solo comparten `cli.py`, `red.py` y `viz.py`.

## 2. Punto de entrada: `cli.py`

El paquete expone `main` en [`__init__.py#L2`](../src/espectrometria/__init__.py#L2), y `pyproject.toml` registra el script `espectrometria = "espectrometria:main"`. Por eso `uv run espectrometria ...` llama a [`main`](../src/espectrometria/cli.py#L63).

**`main` (L63-82).** Construye el `argparse` con dos opciones globales (`--datos`, `--salida`, L65-66) y dos subcomandos. Cada subcomando asocia su función con `set_defaults(f=...)` (L72, L80), y al final `a.f(a)` (L82) despacha. Es la forma más corta de tener subcomandos sin una tabla de despacho. Detalles:

- En `sentinel`, `--zona` y `--bbox` forman un grupo mutuamente excluyente y obligatorio (L74-76): o eliges una zona conocida o das tus coordenadas, nunca ambas ni ninguna.
- `--zona` toma sus `choices` directamente de `sentinel.ZONAS` (L75), así que añadir una zona en un solo sitio la hace aparecer en la ayuda.
- `--nubes` usa `%%` en la ayuda (L78) porque `argparse` formatea con `%`.

**`cmd_epic` (L17-39).**

1. Pide la lista de fechas con imágenes (`epic.disponibles`, L18).
2. Calcula el rango: `hasta` es el último día disponible si no se da (L19); `desde` es `hasta - (dias - 1)` días si no se da (L20). Fíjate en que `--dias` se ignora si pasas `--desde`.
3. Filtra las fechas disponibles dentro del rango (L21). Se compara con `<=` entre cadenas ISO porque `AAAA-MM-DD` ordena igual como texto que como fecha. Es también la razón por la que los días sin imágenes simplemente no aparecen, en vez de dar error.
4. Por cada día: baja los metadatos, muestrea `--por-dia` tomas, descarga cada una y la clasifica (L23-27). Acumula tres cosas: `hojas` (ruta y toma, para la cuadrícula), `serie` (fecha y resultado, para el área apilada) y `tabla` (para el CSV) (L28-31).
5. Si no hubo nada, termina con `SystemExit` y un mensaje (L33-34).
6. Crea la carpeta de salida y escribe dos PNG y un CSV (L35-38).

**`cmd_sentinel` (L42-60).**

1. Resuelve el recuadro: `--bbox` se parte por comas y se convierte a `float`; si no, se usa la zona predefinida (L43). `nombre` ("bbox" o la zona) decide el nombre de los archivos de salida (L44).
2. Rango por defecto: hasta hoy, un año atrás (L45-46).
3. `sentinel.buscar` devuelve las escenas (L47); si no hay, mensaje de error que sugiere subir `--nubes` o ampliar fechas (L48-49).
4. Por cada escena calcula el espectro (L53), guarda la fila para la gráfica y la fila de la tabla. La fila del CSV mezcla el espectro y los índices en un solo diccionario, redondeado a 4 decimales (L55).
5. Genera la gráfica y el CSV (L58-59).

**`_csv` (L10-14).** Escribe con `csv.DictWriter` tomando las columnas de la primera fila (`list(filas[0])`). Por eso `cmd_epic` y `cmd_sentinel` terminan antes con `SystemExit` si no hay filas: `filas[0]` fallaría con una lista vacía. Se abre con `newline=""` y UTF-8 para que no aparezcan líneas en blanco extra en Windows.

## 3. Red: `red.py`

25 líneas con solo la biblioteca estándar (`urllib`, `json`). Hay tres funciones públicas: [`get`](../src/espectrometria/red.py#L13) devuelve bytes (para imágenes), [`get_json`](../src/espectrometria/red.py#L17) devuelve el JSON ya parseado y [`post_json`](../src/espectrometria/red.py#L21) envía un cuerpo JSON (para la búsqueda STAC). Las tres pasan por [`_abrir`](../src/espectrometria/red.py#L8), que aplica el tiempo máximo de espera.

Por qué no `requests`: para tres llamadas HTTP simples no compensa una dependencia más. El `User-Agent` identificado (L5) es cortesía con los servidores públicos. El `timeout` por defecto es de 60 s; la descarga de imágenes sube a 120 s ([`epic.py#L34`](../src/espectrometria/epic.py#L34)).

Nota: `rasterio` no pasa por este módulo. Abre las URL de los COG con GDAL, que hace su propio HTTP (ver sección 5).

## 4. Ruta EPIC: `epic.py` y `analisis.py`

### Contexto científico

EPIC (Earth Polychromatic Imaging Camera) viaja en el satélite DSCOVR, situado en el punto de Lagrange L1 entre el Sol y la Tierra, a unos 1,5 millones de km. Desde ahí ve siempre el hemisferio iluminado y completo. Como la Tierra gira, las ~13 fotos de un día muestran continentes distintos de frente: así se obtienen "todos los ángulos". El instrumento mide 10 bandas entre 317 y 780 nm, pero la API pública solo ofrece imágenes RGB; las bandas L1B requieren cuenta Earthdata.

### `epic.py`

- [`disponibles`](../src/espectrometria/epic.py#L9): llama a `/api/natural/available`, que devuelve las fechas con datos, y las ordena.
- [`metadatos`](../src/espectrometria/epic.py#L14): `/api/natural/date/<fecha>` devuelve una lista de tomas. Cada toma trae `identifier` (una marca de tiempo `AAAAMMDDhhmmss`), `image` (nombre del archivo), `date` y `centroid_coordinates` (lat/lon del punto sub-satelital, que usa `viz.hoja_epic`).
- [`muestrear`](../src/espectrometria/epic.py#L19): elige `n` tomas igualmente separadas dentro del día. El paso es `(len - 1) / (n - 1)` y se redondea el índice (L23-24). Si pides más tomas de las que hay, devuelve todas (L21-22). Con `n = 1` el `max(n - 1, 1)` evita dividir por cero y devuelve la primera. Repartir por igual, en lugar de coger las primeras `n`, es lo que garantiza ángulos distintos: tomas consecutivas apenas se diferencian en la rotación.
- [`descargar`](../src/espectrometria/epic.py#L27): construye la URL de archivo a partir del `identifier`: `/archive/natural/AAAA/MM/DD/jpg/<image>.jpg` (L29-33). Si el archivo ya existe en disco no vuelve a bajarlo (L31): esa es la caché. Crea las carpetas bajo demanda (L32).

### `analisis.clasificar_epic` ([L8-26](../src/espectrometria/analisis.py#L8))

Esto **no es espectroscopía**: solo hay tres canales (rojo, verde, azul) procesados para mostrarse, así que se aplican reglas de color. El proceso:

1. Carga la imagen, la convierte a RGB y escala a 0-1 como `float32` (L14). Se separan canales y se calculan el máximo y el mínimo por píxel (L15-16).
2. **Disco** (L17): `max > 0.06`. El espacio es casi negro; todo lo demás es planeta. Todas las fracciones se calculan sobre estos píxeles, no sobre la imagen entera.
3. **Nubes/hielo** (L18): mínimo > 0,45 (brillante en los tres canales) y `max - min < 0.2` (poco saturado, o sea blanco/gris). Una nube dispersa todas las longitudes de onda por igual, así que se ve blanca. El hielo y la nieve también, por eso se agrupan: en RGB son indistinguibles.
4. **Océano** (L20): del resto, píxeles donde el azul domina sobre verde y rojo. El agua absorbe el rojo y deja pasar y dispersar el azul; además, la atmósfera dispersa azul (dispersión de Rayleigh).
5. **Vegetación** (L21): del resto no oceánico, el verde manda (`g > r` y `g >= b`). La clorofila absorbe rojo y azul y refleja algo de verde.
6. **Suelo** (L22): lo que queda (desiertos, tierra, tonos rojizos).
7. El resultado (L24-25) es un diccionario con la fracción de cada clase y el `rgb_medio` del disco.

El orden importa: cada clase se evalúa sobre lo que no ha capturado la anterior (`resto`, `~mar`, `~veg`), así las cuatro suman 1. Los umbrales son aproximados, ajustados a ojo, y no se han validado. Un océano con reflejo solar (sunglint) puede salir como nube; una nube fina sobre el mar, como océano.

## 5. Ruta Sentinel-2: `sentinel.py`

Es el módulo donde está la espectroscopía real.

### Contexto científico: reflectancia y bandas

La **reflectancia** es la fracción de la luz solar incidente que una superficie devuelve en cada longitud de onda (0 = absorbe todo, 1 = refleja todo). Cada material tiene un patrón propio, su **firma espectral**, que sale de cómo interactúa la luz con su composición:

- **Vegetación**: la clorofila absorbe fuertemente el azul y el rojo (para la fotosíntesis) y refleja algo de verde; por eso las plantas son verdes. Entre 700 y 800 nm la reflectancia sube bruscamente (el "borde rojo", bandas `rededge1-3`): la estructura interna de la hoja, con aire entre células, dispersa el infrarrojo cercano (NIR) casi sin absorberlo. El resultado es un NIR mucho mayor que el rojo, que es lo que mide el NDVI.
- **Agua**: absorbe cada vez más conforme aumenta la longitud de onda; en el NIR y el SWIR casi no refleja nada. Refleja algo de verde y azul.
- **SWIR (infrarrojo de onda corta, 1610 y 2190 nm)**: el agua líquida de las hojas absorbe aquí (de ahí el NDMI), y los minerales con grupos hidroxilo (OH), como las arcillas, tienen una absorción característica cerca de 2200 nm. Es la región más útil para geología.
- **Óxidos de hierro** (suelos rojizos): absorben en azul y UV y reflejan rojo, así que el cociente rojo/azul es alto.

### Constantes (L10-24)

- [`BANDAS`](../src/espectrometria/sentinel.py#L12): diccionario nombre de banda a longitud de onda central en nm. Los nombres coinciden con las claves de los *assets* (archivos) de Earth Search, lo que permite usarlos directamente como clave (`a[b]["href"]`, L64). Son 11 de las 13 bandas de Sentinel-2; el diccionario conserva el orden de inserción, que `viz.espectros` usa como eje X.
- [`SCL_VALIDOS`](../src/espectrometria/sentinel.py#L17): la banda SCL (Scene Classification Layer) del producto L2A clasifica cada píxel (4 vegetación, 5 suelo, 6 agua, 7 sin clasificar, 8-10 nubes, 3 sombra de nube, 11 nieve/hielo, etc.). Se aceptan 4, 5, 6 y 11. Se descartan nubes y sombras, que contaminarían la media. El 11 se acepta a propósito: los salares como Uyuni, de sal blanca brillante, el clasificador los marca como nieve (11); si se excluyera, Uyuni quedaría sin píxeles válidos.
- [`ZONAS`](../src/espectrometria/sentinel.py#L19): cuatro recuadros de ~0,1° (≈ 10 km) en lon/lat, orden `(oeste, sur, este, norte)`, elegidos por ser contrastantes: selva, arena, desierto mineral y salar.

### `buscar` ([L27-46](../src/espectrometria/sentinel.py#L27))

Consulta la API STAC (un catálogo estándar de imágenes de satélite) con un POST:

1. Cuerpo (L29-33): colección `sentinel-2-l2a`, `bbox`, rango de fechas y filtro `eo:cloud_cover < nubes_max`. El filtro es de la escena completa, no del recuadro. `limit: 200` sin paginar.
2. **Cobertura completa** (L34-39): el bbox de cada escena debe contener entero al recuadro pedido. Una escena que solo lo toca por un borde daría píxeles vacíos.
3. **Una por día** (L40-42): si dos escenas son del mismo día (por ejemplo, de teselas vecinas o de los dos satélites), se queda con la de menos nubes.
4. **Muestreo uniforme en el tiempo** (L43-45): ordena por fecha y, si hay más de `n`, toma `n` elementos igualmente espaciados con la misma fórmula que `epic.muestrear`. Así se ve la evolución a lo largo del periodo y no las `n` primeras semanas.

### `leer_banda` ([L49-54](../src/espectrometria/sentinel.py#L49))

Lectura de ventana de un COG por HTTP. Un *Cloud Optimized GeoTIFF* guarda sus datos en teselas y con una cabecera al inicio, de modo que se puede pedir solo una región con *HTTP range requests*. Aquí no se baja la banda entera (decenas de MB), solo los bytes de la ventana:

1. `transform_bounds` convierte el recuadro de lon/lat (EPSG:4326) al sistema de coordenadas del raster, que es UTM (L52).
2. `from_bounds` lo convierte en una ventana en píxeles (L52).
3. `ds.read(..., out_shape=(px, px), resampling=...)` lee y redimensiona a 128×128 en la misma operación (L53). Gracias a esto, bandas de resolución distinta (10, 20 y 60 m) quedan alineadas en la misma cuadrícula y se pueden mezclar píxel a píxel, aunque sea de forma aproximada.
4. `boundless=True, fill_value=0` (L54): si la ventana sobrepasa el borde del raster, rellena con 0 en lugar de fallar. El 0 se descarta luego como "sin dato".

El remuestreo por defecto es `average` (promedia, adecuado para reflectancia continua); para el SCL se usa `nearest` porque promediar clases (4 y 6) inventaría una clase falsa.

### `espectro` ([L57-73](../src/espectrometria/sentinel.py#L57))

Devuelve un diccionario con la reflectancia media de cada banda y la fracción de píxeles válidos (`validos`).

1. `rasterio.Env(...)` (L60): las opciones de GDAL `GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR` y `CPL_VSIL_CURL_ALLOWED_EXTENSIONS` evitan que GDAL liste directorios y pida archivos auxiliares al abrir cada URL. Son peticiones inútiles en un bucket de AWS.
2. **Máscara** (L61-62): lee el SCL y `np.isin(..., SCL_VALIDOS)` da `ok`, un booleano por píxel. `validos` es su media.
3. Por cada banda (L63-72): lee los números digitales (`dn`) como `float64`; arma la máscara `m = ok & (dn > 0)` (válido y con dato); si no queda ningún píxel, `NaN` (L66-68).
4. **Conversión a reflectancia** (L69-72): `reflectancia = dn * scale + offset`, con `scale` y `offset` leídos de los metadatos `raster:bands` del asset (por defecto 1e-4 y 0).
5. **El detalle del offset BOA.** Desde 2022 los productos L2A de la ESA llevan una desviación de +1000 en los números digitales (BOA offset de -0,1 en reflectancia). Earth Search ya la ha restado al generar sus COG si la propiedad `earthsearch:boa_offset_applied` del item es verdadera, pero el metadato de banda sigue declarando `offset = -0.1`. Aplicarlo otra vez daría reflectancias negativas en zonas oscuras (agua, sombra, selva en el rojo). Por eso L71 usa `0` cuando esa propiedad está presente y solo en otro caso el offset declarado.
6. Se promedia solo sobre `m`: la media es de los píxeles limpios.

### `indices` ([L80-89](../src/espectrometria/sentinel.py#L80))

`_nd(a, b) = (a - b) / (a + b)` es la diferencia normalizada: acota el resultado entre -1 y 1 y cancela, en parte, las variaciones de iluminación, que afectan igual a ambas bandas.

| Índice | Bandas | Razonamiento físico |
|---|---|---|
| `ndvi` (L83) | NIR (842 nm) y rojo (665 nm) | La clorofila absorbe el rojo; el mesófilo de la hoja dispersa el NIR. Cuanta más vegetación verde, mayor la diferencia. |
| `ndwi` (L84) | verde (560 nm) y NIR | Al revés: el agua refleja más verde que NIR (absorbe el NIR), así que el signo se invierte y valores positivos indican agua. La vegetación da negativo. |
| `ndmi` (L85) | NIR y SWIR1 (1610 nm) | El agua de las hojas absorbe SWIR1 pero no NIR; más agua en la planta, mayor contraste. |
| `nbr` (L86) | NIR y SWIR2 (2190 nm) | Tras un incendio cae el NIR (menos hoja) y sube el SWIR2 (suelo, ceniza, carbón): el índice cae. Útil también para separar suelo de vegetación. |
| `arcillas` (L87) | SWIR1 / SWIR2 | Las arcillas absorben cerca de 2200 nm por sus enlaces Al-OH; SWIR2 baja y el cociente supera 1. |
| `oxido_hierro` (L88) | rojo / azul | Los óxidos de hierro (hematita, goetita) absorben azul y reflejan rojo. |

Los dos últimos son cocientes simples, no diferencias normalizadas, así que no están acotados entre -1 y 1.

Las divisiones se hacen con valores medios de la zona. Con `NaN` en una banda (cero píxeles válidos) el índice sale `NaN`. Si `a + b == 0` con `float` de Python se lanzaría `ZeroDivisionError`; en la práctica la reflectancia nunca da exactamente 0 tras promediar.

## 6. Gráficas: `viz.py`

Se fuerza el backend `Agg` (L4) para generar PNG sin ventana, de modo que funciona igual en un servidor o por consola. Cada función guarda la figura y la cierra (`plt.close`) para no acumular memoria.

- [`hoja_epic`](../src/espectrometria/viz.py#L14): cuadrícula de `columnas` (4) por las filas necesarias. `nf = -(-n // columnas)` es el techo de la división entera (L17). Se apagan todos los ejes (L19-20) para que las celdas sobrantes queden vacías. Cada título muestra fecha, hora UTC y lat/lon del centro del disco (L24): permite ver qué parte de la Tierra mira la cámara.
- [`serie_epic`](../src/espectrometria/viz.py#L29): gráfico de área apilada de las cuatro clases en %, con colores fijos por clase (`_COL`, L11). Como suman 100 %, el eje Y va de 0 a 100 (L36). Aviso: las fechas son las de las tomas muestreadas, no una serie continua, así que las pendientes entre días son líneas rectas entre pocos puntos.
- [`espectros`](../src/espectrometria/viz.py#L45): dos paneles. A la izquierda, una curva reflectancia contra longitud de onda por fecha (colores de `viridis`, de la más antigua a la más reciente, L51-53). A la derecha, NDVI, NDWI y NDMI en el tiempo (L59-60), que muestran cambios estacionales. Importa `indices` dentro de la función (L47), aunque ya hay `from .sentinel import BANDAS` arriba: es redundante y funciona igual.

## 7. Decisiones de diseño

- **Pocas dependencias**: HTTP con la biblioteca estándar; `rasterio` solo porque GDAL maneja COG con lectura parcial, algo que no merece reimplementar.
- **Lectura por ventana**: cada banda de una escena Sentinel-2 completa pesa decenas de MB; con ~12 lecturas por escena y 6 escenas, bajarlas enteras serían GB. Con ventanas, mucho menos (orden de magnitud estimado, no medido).
- **Caché solo para EPIC**: las fotos JPG son archivos pequeños y fijos. Para Sentinel no hay caché propia: es una posible mejora.
- **Dos rutas separadas con honestidad sobre su alcance**: `analisis.py` lo dice en su docstring (L1: "no espectroscopía") y apunta a `sentinel` para el espectro real.
- **Muestreo uniforme en el tiempo**, tanto en EPIC (ángulos del día) como en Sentinel (fechas del periodo), con la misma fórmula de índices equiespaciados.
- **Sin estado global ni clases**: cada función recibe lo que necesita y devuelve diccionarios; el CLI es el único que conoce el flujo completo.
