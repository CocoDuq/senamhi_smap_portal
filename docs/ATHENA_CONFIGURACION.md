# Configuración de ATHENA

## Instalación y actualización

Para una instalación nueva, extrae el ZIP completo y sigue el inicio rápido del README. El visor se abre desde `http://127.0.0.1:8000`, con Python activo; no se abre directamente el HTML.

Para actualizar una instalación existente:

1. Detén Python con `Ctrl+C`.
2. Conserva `.env`, `.venv/` y toda la carpeta `data/`.
3. Reemplaza las carpetas `frontend/`, `backend/`, `config/` y `scripts/`. Si personalizaste `config/modules.json`, combina la lista y conserva tus módulos.
4. Conserva también tus personalizaciones de productos y mapas base si ya existían.
5. Usa `BASEMAP_URL=auto` en `.env` para un fondo que acompañe el tema. Una URL propia sigue siendo válida.
6. Ejecuta `python manage.py serve` desde tu entorno y recarga el navegador con `Ctrl+F5`.

**No copies el catálogo de ejemplo del ZIP sobre tus datos reales.** ATHENA admite el catálogo de la versión anterior sin migración.

## Nombre, cabecera y temas

ATHENA significa **Sistema de Análisis y moniToreo de Humedad dEl suelo a nivel NAcional**. La cabecera contiene únicamente los logos de MINAM y SENAMHI, el nombre, su significado, la denominación del servicio, «Acerca de» y los botones de tema.

Los logos se cargan localmente desde `frontend/assets/`. El tema oscuro presenta el logo SENAMHI en blanco mediante CSS. La descripción de la plataforma está en `frontend/about.html`. El tema se conserva al navegar y recargar mediante `localStorage` del navegador.

## Textos por producto

Edita `config/products.json`. Las claves coinciden con los IDs del catálogo:

```json
{
  "smap_l4_surface": {
    "label": "SMAP L4",
    "description": "Descripción general del producto.",
    "adjustment": "Descripción del ajuste aplicado, cuando esté definido.",
    "info_title": "Humedad superficial",
    "info_description": "Contenido volumétrico de agua en los primeros 5 cm del suelo.",
    "default_range": [0, 1]
  }
}
```

`label` aparece en el combo. `description` y `adjustment` se muestran debajo; `info_title` e `info_description` alimentan la tarjeta pequeña inferior izquierda. El intervalo debe cumplir `0 ≤ mínimo < máximo ≤ 1`.

No se ha supuesto una corrección local de SMAP L4: el texto del ajuste queda pendiente de tu definición. Pulsa «Actualizar catálogo» para renovar descripciones y fechas. Un producto nuevo registrado aparece automáticamente; sin ficha en este archivo, utiliza el título del catálogo y una descripción pendiente.

Si el usuario consultaba la fecha más reciente, actualizar el catálogo avanza a la nueva fecha disponible. Si eligió un día anterior, se conserva mientras siga publicado. Cada producto presenta únicamente sus propias fechas.

## Apariencia y validación

Hay seis paletas: Tierra y agua, Viridis, Azules, Cividis, Turbo y Verdes y azules. Se definen en `backend/core/palettes.py`, compartido por las teselas y la leyenda. Reinicia Python al cambiar este archivo.

La escala inicial es 0–1 m³/m³. El formulario rechaza cambios fuera de rango. Si el mínimo es igual o mayor que el máximo, deshabilita «Aplicar». La API repite la validación. El botón aplica escala, intervalo y opacidad.

El tema cambia la interfaz y el mapa base automático. **No invierte ni filtra el ráster**, cuya paleta conserva su correspondencia con el dato. La opacidad sí mezcla visualmente la superposición con el fondo.

## Mapas base

El selector está dentro del mapa, debajo del zoom:

| Opción | Fuente | Alcance |
|---|---|---|
| Mapa claro / oscuro | CARTO y OpenStreetMap | Acompaña el tema |
| Calles | OpenStreetMap | Calles y lugares |
| Satélite | Esri World Imagery | Mosaico de referencia |
| NASA Blue Marble | NASA GIBS | Imagen de referencia estática |
| Sin mapa base | Local | Fondo neutro |

Las imágenes de referencia **no corresponden a la fecha del ráster SMAP**. Los proveedores y atribuciones están en `config/basemaps.json`. Para agregar una fuente XYZ, define `id`, `name`, `url`, `attribution`, `max_zoom` y, si procede, `max_native_zoom`. La URL admite `{z}`, `{x}` y `{y}`. NASA Blue Marble tiene zoom nativo máximo 8; los niveles mayores solo la amplían.

Estos servicios pueden consultarse sin claves en esta versión; se mantienen sus condiciones y atribuciones. Acceso público no implica autorización para redistribuir cualquier imagen. Para uso institucional sostenido, verifica capacidad y condiciones del proveedor.

`BASEMAP_URL=auto` activa las alternativas anteriores. Un valor vacío limita la interfaz a fondo neutro, sin solicitar teselas externas. Una URL propia añade y selecciona «Mapa base configurado».

## Capas departamentales e hidrográficas

Cada archivo se importa con su ID y nombre:

```powershell
.venv\Scripts\python.exe manage.py import-vector --input "D:/Capas/departamentos.shp" --id departamentos --title "Límites departamentales" --attribution "Fuente y fecha"
.venv\Scripts\python.exe manage.py import-vector --input "D:/Capas/unidades_hidrograficas.shp" --id hidrografia --title "Límites hidrográficos" --attribution "Fuente y fecha"
```

Conserva juntos `.shp`, `.shx`, `.dbf`, `.prj` y, si existe, `.cpg`. Python convierte a GeoJSON WGS84. Pulsa «Actualizar catálogo» y abre el selector del mapa: cada capa aparece con su propia casilla. Reemplazar un ID existente renueva su geometría al actualizar y conserva su visibilidad.

`peru` conserva su función de límite nacional y máscara de nuevos procesamientos. Cambiarlo no modifica los rásteres publicados: debes reimportarlos o reprocesarlos si cambia la máscara.

## Archivos principales

| Archivo | Uso |
|---|---|
| `frontend/index.html` | Cabecera, tres secciones y tarjetas del mapa |
| `frontend/css/styles.css` | Composición, temas y adaptación móvil |
| `frontend/js/theme-init.js` y `theme.js` | Tema inicial, botones y persistencia |
| `frontend/js/app.js` | Productos, fechas y formularios |
| `frontend/js/map.js` | Mapas base, capas y popup |
| `frontend/js/controls.js` | Leyenda y límites de entrada |
| `frontend/about.html` | Presentación de ATHENA |

## Prueba opcional del navegador

```bash
python -m pip install playwright
python -m playwright install chromium
python -m scripts.check_interface
```

Usa datos temporales y sustituye las teselas externas por imágenes transparentes para revisar interacciones sin depender del proveedor. Playwright no es necesario para ejecutar el visor. `--browser RUTA` permite utilizar un Chromium existente.
