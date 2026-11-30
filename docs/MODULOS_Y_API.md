# Publicar salidas Python y ampliar el portal

## Una salida no llega al navegador por existir en el disco

El flujo es: calcular → validar → escribir el resultado → registrar capa y fecha → consultar el catálogo desde JavaScript. El frontend obtiene solo lo que necesita para mostrar el mapa: imágenes, metadatos y valores puntuales. No recibe rutas de disco ni ejecuta scripts Python.

## Caso 1: tu script ya genera un GeoTIFF

Al finalizar tu procesamiento, llama al importador desde la raíz del proyecto:

```python
from pathlib import Path
from backend.core import catalog
from backend.processing.rasters import import_raster

catalog.init()
import_raster(
    source=Path('data/outputs/mi_humedad_2026-11-20.tif'),
    layer='mi_humedad',
    day='2026-11-20',
    title='Mi producto de humedad',
    boundary=catalog.vector_path('peru'),
    units='m3m3',       # 'percent' si los datos representan 0–100 %
    band=1,
    timezone='America/Lima',
    product='Nombre y versión del producto de origen',
)
```

La alternativa por consola es:

```bash
python manage.py import-raster --input data/outputs/mi_humedad_2026-11-20.tif --layer mi_humedad --date 2026-11-20 --title "Mi producto de humedad" --units m3m3 --timezone America/Lima
```

Acepta una banda seleccionada de un ráster georreferenciado, aplica su escala y offset de almacenamiento, convierte porcentaje si lo declaras, recorta al límite y publica un COG. Los valores físicos fuera de [0,1] detienen la importación: revisa unidades o NoData en el archivo original. No hagas doble conversión si el archivo ya está en m³/m³.

El importador no calcula una media diaria de una pila multibanda. Selecciona una banda o genera primero tu producto diario. Tampoco identifica automáticamente profundidad o método temporal: documenta esos aspectos en tu proceso y en la ficha si utilizas publicación directa.

## Caso 2: tu función genera un array NumPy

```python
import numpy as np
from rasterio.transform import from_origin
from backend.core import catalog
from backend.processing.rasters import clip_array, publish_array

def publicar_resultado(values, affine, day):
    catalog.init()
    values = np.asarray(values, dtype='float32')
    values = clip_array(values, affine, 'EPSG:6933', catalog.vector_path('peru'))
    return publish_array(values, affine, 'EPSG:6933', 'humedad_calculada', day, {
        'title': 'Humedad calculada',
        'product': 'Nombre del cálculo y versión',
        'units': 'm3/m3',
        'depth': '0–5 cm',
        'timezone': 'America/Lima',
        'aggregation': 'Describe aquí tu método diario',
        'is_demo': False,
        'default_range': [0, 1],
        'palette': 'suelo',
    })
```

`values` debe ser una matriz 2D. `affine` y CRS deben describir la cuadrícula verdadera. Representa los huecos con `np.nan`. El publicador conserva la malla, escribe un archivo con revisión única y, cuando terminó correctamente, cambia el registro SQLite en una transacción. Una petición simultánea puede terminar de leer la revisión anterior sin recibir un archivo escrito a medias.

No reutilices `units=m3/m3` para anomalías, percentiles, SWI o categorías. El contrato inicial valida humedad absoluta en [0,1]. Al agregar otra variable deberás ampliar las unidades, rangos, validaciones, leyenda y consulta que correspondan.

## Caso 3: un módulo con su propia ruta de consulta

Cada módulo es un archivo dentro de `backend/modules/`. Ya existe `raster_summary.py`, que muestra una ruta funcional. Su respuesta estadística no se agrega al popup básico.

Ejemplo de contrato para un módulo nuevo:

```python
# backend/modules/mi_modulo.py
INFO = {
    'id': 'mi_modulo',
    'title': 'Mi módulo',
    'endpoint': '/api/modules/mi_modulo',
}

def consultar(params):
    # Validar parámetros y llamar a una función de dominio independiente.
    return {'resultado': 'Respuesta serializable como JSON'}

ROUTES = {'/api/modules/mi_modulo': consultar}
```

Agrega su nombre a `config/modules.json`:

```json
[
  "backend.modules.raster_summary",
  "backend.modules.mi_modulo"
]
```

Reinicia el servidor. Las rutas de módulos deben comenzar por `/api/modules/` y no pueden repetirse. El cliente puede llamar al módulo con `request()` de `frontend/js/api.js`. Coloca la interfaz de ese módulo en otro archivo JS e impórtalo desde `app.js`; añade en HTML únicamente su contenedor. CSS específico también puede separarse en otro archivo.

Los trabajos prolongados deben correr fuera de esta ruta. Una ampliación puede incorporar una cola donde la API entregue un ID de trabajo y el navegador consulte el estado; no conviene mantener bloqueada la petición durante un cálculo pesado.

## API actual

Todos los ejemplos parten de `http://127.0.0.1:8000`.

| Ruta | Resultado |
|---|---|
| `GET /api/health` | Estado del servidor |
| `GET /api/config` | Paletas, zona horaria y mapa base; sin secretos |
| `GET /api/catalog` | Productos, fechas y capas vectoriales registradas |
| `GET /api/point?layer=demo_surface&date=2026-11-25&lat=-3.75&lon=-73.25` | Valor del píxel fuente |
| `GET /api/vectors/peru` | GeoJSON WGS84 |
| `GET /api/modules` | Fichas de módulos habilitados |
| `GET /api/modules/raster_summary?layer=demo_surface&date=2026-11-25` | Estadísticas de píxeles válidos |
| `GET /tiles/demo_surface/2026-11-25/5/9/16.png?palette=suelo&min=0&max=0.6` | Tesela PNG RGBA de 256 × 256 |

El esquema de una consulta válida es:

```json
{
  "layer": "smap_l4_surface",
  "date": "2026-11-20",
  "lat": -3.75,
  "lon": -73.25,
  "value": 0.321,
  "units": "m3/m3",
  "status": "ok",
  "is_demo": false,
  "row": 50,
  "col": 90
}
```

El valor anterior es solo un ejemplo de formato. `row` y `col` son índices desde cero del COG almacenado. Para una coordenada sin cobertura, la API devuelve `value: null` y `status: no_data`. Una capa o fecha inexistente devuelve 404; parámetros inválidos, 400. El navegador muestra únicamente el valor con unidades o `Sin datos`.

El ráster usa remuestreo vecino más cercano para dibujar, y la consulta numérica lee el archivo fuente. Cambiar colores u opacidad no modifica el valor del popup. Los extremos de la paleta saturan los valores fuera del intervalo visual elegido; no los eliminan del dato.

## Descargas futuras

El servidor inicial no publica directorios de datos ni permite explorar rutas arbitrarias. Si añades descarga, usa un endpoint por ID de capa/fecha, resuelve el archivo desde el catálogo y valida permisos si fueran necesarios. Para CSV de una serie, usa un módulo que consulte las fechas registradas y exporte el resultado. Los Shapefiles requieren distribuir todos sus componentes, normalmente en un ZIP; GeoJSON y GeoPackage son alternativas de un solo archivo.
