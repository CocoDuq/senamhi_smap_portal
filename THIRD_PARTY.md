# Fuentes, atribuciones y dependencias

## Código y bibliotecas

El código del portal se entrega como estructura editable para el usuario. Las bibliotecas de terceros conservan sus propias licencias.

| Componente | Uso | Referencia |
|---|---|---|
| Leaflet 1.9.4 | Mapa interactivo | [Leaflet](https://leafletjs.com/), licencia BSD de 2 cláusulas incluida en `frontend/vendor/LEAFLET_LICENSE.txt` |
| Python | HTTP, archivos, configuración y SQLite | [Python](https://www.python.org/) |
| NumPy | Matrices y agregación | [NumPy](https://numpy.org/) |
| Rasterio / GDAL | Lectura, máscara, COG y teselas | [Rasterio](https://rasterio.readthedocs.io/en/stable/) |
| Fiona | Formatos vectoriales | [Fiona](https://fiona.readthedocs.io/) |
| PyProj / PROJ | Coordenadas | [PyProj](https://pyproj4.github.io/pyproj/stable/) |
| h5py | HDF5 | [h5py](https://docs.h5py.org/) |
| Pillow | Codificación PNG | [Pillow](https://pillow.readthedocs.io/) |
| Earthaccess | Descubrimiento y descarga Earthdata | [Earthaccess](https://earthaccess.readthedocs.io/) |

`requirements.txt` declara intervalos compatibles; `requirements-tested.txt` recoge las versiones de las dependencias directas utilizadas en la verificación. Este último no es un bloqueo completo de todas las dependencias transitivas ni garantiza disponibilidad de las mismas ruedas en cada sistema operativo.

## Límite de referencia de Perú

Se incluye el GeoJSON simplificado de **geoBoundaries gbOpen, PER ADM0**. Referencia: Runfola et al. (2020), *geoBoundaries: A global database of political administrative boundaries*, PLOS ONE, [doi:10.1371/journal.pone.0231866](https://doi.org/10.1371/journal.pone.0231866).

- [Proyecto y licencias geoBoundaries](https://www.geoboundaries.org/)
- [Repositorio de la geometría utilizada](https://github.com/wmgeolab/geoBoundaries/blob/main/releaseData/gbOpen/PER/ADM0/geoBoundaries-PER-ADM0_simplified.geojson)
- Distribución gbOpen: CC BY 4.0; verificar también la licencia y fuente original en los metadatos acompañantes.
- Descarga: 26 de noviembre de 2026.
- Archivo local: `data/vectors/peru.geojson`.
- SHA-256 de la geometría incluida: `af3b5dcffbf0d859138a1c24945e3085ad131b1c6ce942f0dba131e623666afd`.

Los metadatos del archivo concreto declaran fuente original Wikimedia Commons, año del límite 2008 y licencia **Public Domain**. La colección gbOpen admite datos de distintas licencias abiertas; no se impone una licencia CC BY nueva a este original de dominio público. Los metadatos recuperados se incluyen en `data/vectors/peru_source_metadata.json`.

Este límite es de referencia y no representa una validación cartográfica institucional. Conserva la procedencia si lo reutilizas. Para publicación oficial sustituye la geometría y su atribución por la fuente correspondiente.

## SMAP y mapa base

La demostración distribuida es sintética y no contiene granulados reales NASA. Cuando utilices SPL4SMGP v8, cita al proveedor según [la página del producto](https://nsidc.org/data/spl4smgp/versions/8), DOI [10.5067/T5RUATAQREF8](https://doi.org/10.5067/T5RUATAQREF8), indicando periodo y subconjunto utilizados.

Los mapas base se consultan mediante servicios externos: [OpenStreetMap](https://www.openstreetmap.org/copyright), [CARTO](https://carto.com/attributions), [Esri World Imagery](https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer) y [NASA GIBS](https://nasa-gibs.github.io/gibs-api-docs/). Se conservan atribuciones; no se incluyen sus teselas en la distribución ni se descargan masivamente. OpenStreetMap tiene su propia [política de teselas](https://operations.osmfoundation.org/policies/tiles/). Los mosaicos satelitales son fondos de referencia, independientes de la fecha de SMAP. Las URLs están en `config/basemaps.json`.

## Identidad institucional y tipografía

Los siguientes recursos se obtuvieron del sitio del Observatorio de SENAMHI para reproducir la cabecera solicitada:

- [Logo del Ministerio del Ambiente](https://observatorio.senamhi.gob.pe/assets/images/logo-minam.jpg), guardado como `frontend/assets/logo-minam.jpg`.
- [Logo SENAMHI](https://observatorio.senamhi.gob.pe/assets/images/logo-senamhi.svg), guardado como `frontend/assets/logo-senamhi.svg`.
- Roboto, versiones latina regular y negrita, servidas por los recursos tipográficos del Observatorio. Los archivos no se modificaron. Se incluye la licencia SIL Open Font License 1.1 en `frontend/assets/fonts/OFL.txt`, procedente de [Roboto Classic](https://github.com/googlefonts/roboto-classic).

La composición CSS se desarrolló para este portal a partir de las capturas aportadas; no se incorpora el código de la aplicación del Observatorio. Los logos identifican a las instituciones y no se presentan como una marca independiente de ATHENA.
