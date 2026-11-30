# ATHENA · Humedad del suelo a nivel nacional

**Sistema de Análisis y moniToreo de Humedad dEl suelo a nivel NAcional.**

Interfaz actualizada según el Observatorio del SENAMHI: cabecera institucional compacta, temas claro y oscuro, página «Acerca de», tres secciones de configuración y selector de fondos y capas dentro del mapa.

**Actualizar una instalación existente:** conserva `.env`, `.venv/` y toda la carpeta `data/`. Reemplaza `frontend/`, `backend/`, `config/` y `scripts/`. Reinicia Python y recarga con `Ctrl+F5`. No sobrescribas tus datos con el catálogo de ejemplo del ZIP. Consulta [Configuración de ATHENA](docs/ATHENA_CONFIGURACION.md).

Prototipo funcional orientado a SENAMHI. Frontend **HTML + CSS + JavaScript**, mapa con Leaflet 1.9.4 y backend **Python**, con servidor HTTP de la biblioteca estándar. No necesita Node, React, Flask ni un servidor de mapas externo para funcionar. Las operaciones geoespaciales sí utilizan bibliotecas especializadas: Rasterio/GDAL, Fiona, NumPy, PyProj y HDF5.

El tema claro utiliza azul `#0049B9` y blanco; el oscuro utiliza superficies azul oscuro y acentos amarillos `#FFCC20`. Se incluyen los logos de MINAM y SENAMHI, con su procedencia en `THIRD_PARTY.md`. La distribución sigue siendo un prototipo editable.

## 1. Qué puedes hacer

- Ver el ráster nacional por fecha y seleccionar un producto registrado.
- Hacer clic y abrir un **map popup** con solo `0.321 m³/m³` o `Sin datos`.
- Ingresar **latitud y longitud WGS84**, centrar el mapa y abrir el mismo popup.
- Cambiar paleta, mínimo, máximo y opacidad; la leyenda utiliza la misma definición de colores que Python.
- Importar GeoTIFF procesados sin modificar el frontend.
- Convertir Shapefile, GeoJSON y GeoPackage a GeoJSON de visualización.
- Descargar límites por FTP/FTPS y registrarlos como capas.
- Descargar SMAP L4 de Earthdata, generar el promedio diario y publicarlo.
- Añadir cálculos en módulos Python independientes y publicar sus resultados mediante un contrato común.

**La distribución incluye seis fechas sintéticas, del 20 al 25 de noviembre de 2026. No son datos de SMAP ni mediciones de SENAMHI.** Se identifican como «SMAP L4 · ejemplo», con una nota breve junto a la variable. Las capas reales requieren tus archivos o tus credenciales Earthdata.

## 2. Inicio rápido en Windows

Usa Python 3.11 o superior de 64 bits; se verificó el proyecto con Python 3.12. Ejecuta los comandos desde la carpeta que contiene este README.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe manage.py demo
.venv\Scripts\python.exe manage.py serve
```

Si tienes Python 3.12, usa `py -3.12` en el primer comando. No necesitas activar el entorno para usar las rutas anteriores.

Abre **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. Ejemplo de consulta: latitud `-3.75`, longitud `-73.25` (Iquitos). Después de la instalación también puedes usar `start_windows.bat`.

No abras `frontend/index.html` con doble clic: los módulos JavaScript y la API requieren el servidor Python. Para detenerlo, usa `Ctrl+C` en su terminal.

## 3. Inicio rápido en Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python manage.py demo
.venv/bin/python manage.py serve
```

También puedes ejecutar `bash start_linux.sh`. En servidores donde `venv` no esté disponible, instala el paquete de entorno virtual correspondiente a tu distribución. Instala las dependencias en un entorno propio; el paquete no incluye binarios GDAL ni un entorno virtual de otro equipo.

## 4. Estructura del proyecto

| Carpeta o archivo | Responsabilidad |
|---|---|
| `frontend/index.html` | Estructura de la página |
| `frontend/css/styles.css` | Diseño, colores institucionales y adaptación móvil |
| `frontend/js/app.js` | Coordina selección de fecha, capa, búsqueda y eventos |
| `frontend/js/map.js` | Mapa, teselas, capas vectoriales y popup |
| `frontend/js/api.js` | Peticiones HTTP a Python |
| `frontend/js/controls.js` | Controles y leyenda |
| `frontend/vendor/` | Leaflet local y su licencia |
| `backend/server.py` | Servidor, rutas y respuestas HTTP |
| `backend/core/config.py` | Configuración y rutas |
| `backend/core/catalog.py` | Registro de productos, fechas y vectores en SQLite |
| `backend/core/palettes.py` | Definición compartida de paletas |
| `backend/services/point.py` | Consulta del píxel fuente |
| `backend/services/tiles.py` | Representación del ráster como teselas PNG |
| `backend/ingest/smap.py` | Descarga Earthdata y lectura SPL4SMGP |
| `backend/ingest/ftp.py` | Descarga FTP/FTPS |
| `backend/processing/daily.py` | Ventanas horarias y agregación diaria |
| `backend/processing/rasters.py` | Importación, máscara nacional y publicación COG |
| `backend/processing/vectors.py` | Conversión vectorial y extracción ZIP |
| `backend/modules/` | Un archivo por módulo de cálculo o consulta adicional |
| `config/modules.json` | Registro de módulos Python habilitados |
| `scripts/update_recent.py` | Actualización por lotes para el programador de tareas |
| `data/raw/` | HDF5 descargados |
| `data/incoming/` | Archivos descargados por FTP u otros insumos |
| `data/processed/` | Rásteres publicados en formato COG |
| `data/vectors/` | Límites y GeoJSON publicados |
| `data/outputs/` | Espacio para futuras salidas de cálculo |
| `data/catalog.sqlite` | Catálogo persistente, creado automáticamente |
| `docs/` | Guías técnicas y de operación |
| `deploy/` | Ejemplos de servicio y proxy inverso |
| `tests/` | Verificación de la agregación, formatos y API |

Los archivos de datos quedan fuera del código del frontend. No copies GeoTIFF pesados a la carpeta pública.

## 5. Arquitectura recomendada

La descarga y el procesamiento se ejecutan como trabajos separados. Navegar por el mapa no dispara descargas a NASA ni vuelve a calcular el promedio diario.

```mermaid
flowchart TD
  A["Earthdata / HDF5"] --> B["Proceso diario Python"]
  C["GeoTIFF procesado"] --> D["Importador Python"]
  B --> E["COG + catálogo SQLite"]
  D --> E
  E --> F["API de consulta"]
  E --> G["Teselas de colores"]
  F --> H["HTML + CSS + JS"]
  G --> H
  I["FTP / SHP / GeoJSON"] --> J["Conversión vectorial"]
  J --> H
```

El GeoTIFF conserva el CRS y la cuadrícula del procesamiento. Solo las imágenes para el navegador se reproyectan a Web Mercator. El popup transforma la coordenada WGS84 al CRS fuente y lee **el píxel que la contiene**, sin interpolar ni estimar valores subpíxel.

## 6. Configuración y credenciales

Copia `.env.example` como `.env` en la raíz. Este último se queda en Python; el navegador no recibe las contraseñas. Las variables del sistema tienen prioridad sobre `.env`. Reinicia el servidor si cambias configuración.

```ini
HOST=127.0.0.1
PORT=8000
DATA_DIR=data
TIMEZONE=America/Lima
EARTHDATA_USERNAME=tu_usuario
EARTHDATA_PASSWORD=tu_contraseña
SMAP_VERSION=008
MIN_DAILY_COVERAGE=1.0
```

`DATA_DIR` puede ser una ruta absoluta, por ejemplo `D:/HumedadSuelo/datos`. Una ruta relativa se interpreta desde la raíz del proyecto. Evita compartir `.env`. Si la contraseña contiene `#` o espacios, puedes poner el valor completo entre comillas. No escribas credenciales en los archivos JavaScript.

Con `BASEMAP_URL=auto`, el fondo CARTO acompaña el tema claro u oscuro. El selector bajo el zoom permite elegir calles OpenStreetMap, satélite Esri, NASA Blue Marble o fondo neutro. Para trabajar sin proveedores externos, configura `BASEMAP_URL=`; el límite nacional, las teselas del ráster y la consulta seguirán funcionando localmente. Una URL propia conserva la configuración anterior. Para publicación de alto tráfico, utiliza un proveedor adecuado y conserva sus atribuciones y condiciones de uso.

Guía detallada: [Credenciales y consumo de SMAP](docs/SMAP_Y_CREDENCIALES.md).

## 7. Publicar tus GeoTIFF ya procesados

No basta con copiar un archivo: debes registrarlo, con su fecha y sus unidades. Desde Windows:

```powershell
.venv\Scripts\python.exe manage.py import-raster --input "D:/Resultados/SMAP_L4_2026-11-20.tif" --layer smap_l4_surface --date 2026-11-20 --title "SMAP L4 · superficie" --units m3m3 --timezone America/Lima
```

Usa `--units percent` si los datos están en porcentaje volumétrico: el importador divide entre 100. El valor `25` pasa a `0.25 m³/m³`. No se infieren unidades por el máximo de los datos.

Se requiere un CRS correcto y un NoData declarado. Usa `--band 2` si corresponde otra banda. Por defecto se recorta con el vector registrado como `peru`, o con `data/vectors/peru.geojson` si aún no está registrado. Puedes especificar `--boundary "D:/Limites/peru.shp"`.

Cada combinación `--layer` + `--date` identifica una publicación. Volver a importarla actualiza el catálogo y cambia su revisión. Los archivos publicados tienen nombres inmutables para permitir consultas simultáneas. Las revisiones anteriores se conservan en disco; se pueden depurar después de respaldar y comprobar que ya no estén referenciadas en SQLite.

Pulsa **Actualizar catálogo** en el visor. La capa y sus fechas aparecen automáticamente. Para muchos días, repite el comando por fecha o usa una llamada desde tu propio script: [Salidas de Python y módulos](docs/MODULOS_Y_API.md).

## 8. Sustituir el límite nacional y cargar otras capas

Se incluye un límite de referencia de geoBoundaries, con atribución. Para uso institucional, reemplázalo por el límite validado que utilices en SENAMHI:

```powershell
.venv\Scripts\python.exe manage.py import-vector --input "D:/Limites/Peru.shp" --id peru --title "Límite nacional" --attribution "Fuente institucional y fecha"
.venv\Scripts\python.exe manage.py import-vector --input "D:/Limites/departamentos.geojson" --id departamentos --title "Departamentos" --attribution "Fuente y fecha"
```

Para Shapefile deben estar juntos los archivos `.shp`, `.shx`, `.dbf` y `.prj`; conserva también `.cpg` si existe. No se carga un `.shp` aislado en JavaScript: Python convierte la capa a GeoJSON WGS84. En GeoJSON las coordenadas son `[longitud, latitud]`; el formulario del visor las solicita por separado con sus etiquetas.

Reemplazar el límite actualiza la referencia cartográfica. Para modificar la máscara de rásteres ya publicados debes **reprocesarlos o reimportarlos**. Consulta [Vectores y FTP](docs/VECTORES_Y_FTP.md).

## 9. Consumir SMAP L4 real

Después de configurar Earthdata:

```powershell
.venv\Scripts\python.exe manage.py update-smap --date 2026-11-20
```

O separa las fases:

```powershell
.venv\Scripts\python.exe manage.py download-smap --date 2026-11-20
.venv\Scripts\python.exe manage.py process-smap --date 2026-11-20 --input-dir data/raw/smap_l4
```

La capa resultante se registra como `smap_l4_surface`, en m³/m³. Para 0–100 cm puedes usar `--variable sm_rootzone` al procesar o actualizar; se registra como una capa diferente.

**Criterio diario:** `America/Lima`, de 00:00 a 24:00 local, equivalente a 05:00 UTC hasta 05:00 UTC del día siguiente. Las medias de 3 horas se ponderan por las horas que se solapan con el día; en un día peruano completo participan nueve intervalos. Los dos intervalos de borde se prorratean suponiendo humedad uniforme dentro de cada bloque de 3 horas. Es una aproximación explícita: los datos de 3 horas no permiten reconstruir exactamente sus fracciones horarias. Con `--timezone UTC` son ocho intervalos completos de igual peso.

Por defecto se requieren **24 horas válidas por píxel** (`MIN_DAILY_COVERAGE=1.0`). Los huecos quedan como NoData y no se rellenan. Una fecha sin píxeles válidos no se publica. No se debe presentar una fecha reciente incompleta como si fuera el último día disponible.

La descarga implementada obtiene **granulados globales HDF5**, aunque se busquen con el bbox de Perú. Ese filtro no recorta el contenido transferido. Para periodos extensos habrá consumo considerable de disco y red. Si ya tienes GeoTIFF diarios, utiliza el importador; para un servicio de gran volumen, incorpora un adaptador de subconjuntos Harmony o un almacenamiento regional. Detalles en la guía SMAP.

## 10. Actualización automática diaria

El script de actualización revisa los últimos siete días hasta `hoy − 3 días` y omite fechas ya publicadas. Ese margen es configurable y no garantiza la disponibilidad del proveedor. Las fechas fallidas se reintentan en futuras ejecuciones dentro de la ventana.

```powershell
.venv\Scripts\python.exe -m scripts.update_recent --days 7 --lag 3
```

Ejecuta desde la raíz. El script genera un bloqueo temporal `data/update.lock`, registra resultados y devuelve código de error si hubo fallos. `--force` permite recalcular días existentes. Si un cierre abrupto dejó el bloqueo, comprueba que no exista otro proceso activo antes de borrarlo.

Consulta [Operación y despliegue](docs/OPERACION.md) para cron, Programador de tareas de Windows, servicio Linux y proxy inverso. Esta distribución no crea tareas ni publica servicios en tu equipo automáticamente.

## 11. Añadir módulos

Cada cálculo debe vivir en un archivo independiente. `backend/modules/raster_summary.py` es un ejemplo funcional de consulta estadística; su ruta se habilita en `config/modules.json`. Un cálculo que genere un ráster llama a `publish_array()` o `import_raster()`, y el visor lo descubre al actualizar el catálogo.

Para cálculos de varios minutos, usa un trabajo separado y publica al terminar. Evita ejecutarlos dentro de una petición HTTP. Más adelante puedes añadir una cola de tareas, autenticación y descarga autorizada sin acoplar la lógica hidrológica al HTML. No se incluyen botones de descarga o módulos analíticos sin implementar.

Ver [Contrato de publicación y API](docs/MODULOS_Y_API.md).

## 12. Pruebas y alcance

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las pruebas cubren la ventana diaria UTC−5 y UTC, ponderación, huecos y duplicados, lectura HDF5 con fixtures globales dispersos, consulta del píxel, conversión de porcentajes, formato COG, API, NoData, estilos inválidos, actualización de caché y rutas privadas. Se ejecutan con archivos temporales, sin credenciales ni descargas NASA. La integración autenticada de NASA y de tu servidor FTP debe verificarse con tus accesos.

El servidor HTTP nativo es una base funcional para desarrollo y un piloto con carga moderada. Para acceso institucional público usa proxy inverso con HTTPS y límites de solicitudes, y verifica capacidad con el volumen de usuarios esperado. SQLite y los COG locales permiten una primera etapa; un despliegue distribuido requerirá catálogo y almacenamiento compartidos. No incluye autenticación de usuarios, cola de cálculos, descargas públicas ni pruebas de carga.

## 13. Documentación y fuentes

- [SMAP, unidades, credenciales y criterio diario](docs/SMAP_Y_CREDENCIALES.md)
- [Shapefile, GeoJSON, GeoPackage y FTP/FTPS](docs/VECTORES_Y_FTP.md)
- [Cómo conectar tus salidas Python y agregar módulos](docs/MODULOS_Y_API.md)
- [Operación, actualización, despliegue y solución de errores](docs/OPERACION.md)
- [Dependencias, datos de referencia y licencias](THIRD_PARTY.md)
- [NSIDC: SPL4SMGP v8](https://nsidc.org/data/spl4smgp/versions/8)
- [Guía oficial SMAP L4 v8](https://nsidc.org/sites/default/files/documents/user-guide/multi_spl4smau-v008-userguide.pdf)
- [Earthaccess](https://earthaccess.readthedocs.io/en/latest/)
- [Rasterio](https://rasterio.readthedocs.io/en/stable/)
- [Leaflet](https://leafletjs.com/reference.html)

No interpretes colores absolutos como categorías de sequía o saturación. Este visor inicial representa contenido volumétrico; esas categorías requieren umbrales o indicadores adicionales.
