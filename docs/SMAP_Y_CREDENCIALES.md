# SMAP L4: acceso y definición del dato

## Producto seleccionado

| Atributo | Configuración inicial |
|---|---|
| Colección | SPL4SMGP, versión 008 |
| Variable | `Geophysical_Data/sm_surface` |
| Profundidad | 0–5 cm |
| Unidades de origen y destino | m³/m³ |
| Alternativa implementada | `sm_rootzone`, 0–100 cm |
| Malla del archivo global | EASE-Grid 2.0, EPSG:6933, 1624 × 3856 |
| Resolución nominal | 9 km |
| Resolución temporal de origen | Medias de 3 horas |
| Salida publicada | Un COG por variable y día local |

La humedad L4 es una estimación de un sistema de asimilación de datos y modelación. No equivale a una medición puntual in situ. El aumento del zoom solo agranda los píxeles visibles; no mejora la resolución del producto.

## Credenciales Earthdata

1. Crea una cuenta gratuita en [NASA Earthdata Login](https://urs.earthdata.nasa.gov/).
2. Inicia sesión desde el navegador y acepta los términos o autorizaciones que el proveedor muestre para SPL4SMGP.
3. Copia `.env.example` a `.env`.
4. Completa `EARTHDATA_USERNAME` y `EARTHDATA_PASSWORD`.
5. Ejecuta `python manage.py download-smap --date 2026-11-20` desde tu entorno.

`earthaccess` autentica con las variables del entorno cuando se define un usuario. También admite `.netrc` y acceso interactivo si no hay variables. Para tareas programadas, usa variables o `.env`; una tarea sin terminal no debe depender de un diálogo interactivo. No entregues credenciales al navegador ni las incluyas en un ZIP compartido.

Si recibes 401/403, verifica la cuenta, las autorizaciones en Earthdata y el acceso de red de tu institución. El script no evade restricciones del proveedor. Si la búsqueda devuelve cero resultados, comprueba fecha y versión antes de atribuirlo a una contraseña.

## Definición diaria y limitación de los bloques de borde

La configuración por defecto es día calendario peruano. Para el día D:

```text
inicio UTC: D 05:00
fin UTC:    D+1 05:00 (excluido)
```

El nombre del archivo `gph` identifica el centro del bloque. Por ejemplo, `T043000` representa 03:00–06:00 UTC. No se interpreta como una observación instantánea.

| Bloque UTC | Participación en el día peruano D |
|---|---:|
| D 03:00–06:00 | 1 hora |
| D 06:00–09:00 | 3 horas |
| D 09:00–12:00 | 3 horas |
| D 12:00–15:00 | 3 horas |
| D 15:00–18:00 | 3 horas |
| D 18:00–21:00 | 3 horas |
| D 21:00–D+1 00:00 | 3 horas |
| D+1 00:00–03:00 | 3 horas |
| D+1 03:00–06:00 | 2 horas |

Se calcula `sum(SM_i × horas_i) / sum(horas_i)` por píxel, usando solo valores válidos. Aceptar el píxel requiere alcanzar la cobertura temporal configurada. El prorrateo presupone el mismo valor en todo el intervalo de 3 horas: es una aproximación de la media local, no una reconstrucción exacta de valores horarios. El catálogo guarda los bloques, sus pesos, la ventana UTC y los nombres de los archivos fuente.

Para un promedio UTC sin fraccionar intervalos:

```bash
python manage.py update-smap --date 2026-11-20 --timezone UTC
```

No mezcles días UTC y locales dentro de una misma serie. Las importaciones de GeoTIFF deben declarar la convención con `--timezone`, y su proceso de origen debe respetarla.

## NoData, cobertura y revisiones

El lector reconoce `_FillValue` y excluye valores no finitos o fuera de [0,1]. Exige el HDF5 global original y comprueba su geolocalización frente a la malla EASE2. Los archivos recortados o transformados con otra estructura deben ingresar como GeoTIFF con CRS válido.

En una carpeta con varias revisiones del mismo intervalo se selecciona la mayor versión científica y generación disponible de la versión mayor configurada. Se rechaza una mezcla de versiones científicas dentro del día y una copia repetida de la misma revisión en dos subcarpetas. Conserva una estructura de archivos sin duplicados.

La cobertura predeterminada es 1.0, es decir, 24 horas válidas por píxel. Puedes reducirla explícitamente, por ejemplo `--min-coverage 0.75`, pero eso cambia el criterio del producto diario. Documenta la decisión y evita mezclar criterios en una serie. El valor resultante sería la media de las horas disponibles, no una imputación de las faltantes.

El control implementado no constituye una validación científica completa de cada región. Para un producto operativo, incorpora las máscaras y criterios de calidad que tu equipo defina y documente para el uso hidrológico.

## Disco y transferencia

El adaptador descarga granulados globales y solo después lee el subconjunto de Perú. El bbox limita qué archivos se encuentran, no cuántos bytes contiene cada uno. Una prueba corta debe preceder cualquier descarga histórica extensa. Conserva HDF5 si deseas reprocesar; archívalos fuera de la carpeta pública cuando ya estén verificados.

Para una arquitectura regional más eficiente puedes incorporar otro adaptador en `backend/ingest/`:

- Solicitar subconjuntos y transformación mediante Earthdata Harmony, según la colección y las capacidades del servicio.
- Recibir GeoTIFF diarios de un proceso ya operativo y llamar al importador existente.

El paquete no presupone un endpoint OPeNDAP o FTP fijo para NASA. El descubrimiento de archivos se hace mediante Earthaccess/CMR.

## Fuentes

- [Colección y acceso NSIDC](https://nsidc.org/data/spl4smgp/versions/8)
- [Guía oficial v8, especialmente nombres y tiempos de archivo](https://nsidc.org/sites/default/files/documents/user-guide/multi_spl4smau-v008-userguide.pdf)
- [Autenticación Earthaccess](https://earthaccess.readthedocs.io/en/latest/user/howto/authenticate/)
- [Búsqueda Earthaccess](https://earthaccess.readthedocs.io/en/latest/user/explanation/search/)
- [Descargas Earthaccess](https://earthaccess.readthedocs.io/en/latest/user/howto/download-to-local-machine/)
- [Aviso de acceso mediante Harmony](https://nsidc.org/data/user-resources/data-announcements/user-notice-nasa-earthdata-harmony-data-transformation-services-now-available-smap-l2-l4-data-sets)
