# Límites, formatos vectoriales y FTP

## El límite incluido

`data/vectors/peru.geojson` es un límite simplificado de referencia de geoBoundaries gbOpen. No se presenta como cartografía oficial de SENAMHI. Sustitúyelo por el límite que tu institución autorice para el servicio operativo. La fuente y atribución aparecen en `THIRD_PARTY.md` y en el mapa.

La capa vectorial `peru` tiene dos usos: contorno de visualización y máscara predeterminada para procesar nuevas capas. Otras capas, como departamentos o cuencas, sirven de referencia y pueden activarse con casillas. Importar una cuenca adicional no cambia automáticamente la máscara nacional.

## Importar GeoJSON

```bash
python manage.py import-vector --input "D:/capas/peru_oficial.geojson" --id peru --title "Límite nacional" --attribution "Fuente institucional y fecha"
python manage.py import-vector --input "D:/capas/cuencas.geojson" --id cuencas --title "Cuencas hidrográficas" --attribution "Fuente de cuencas"
```

GeoJSON de intercambio debe utilizar WGS84: coordenadas `[longitud, latitud]`, en grados decimales. No coloques coordenadas UTM bajo una etiqueta EPSG:4326; reproyecta desde su CRS verdadero. El importador transforma la geometría a EPSG:4326 y conserva las propiedades. El frontend muestra las geometrías y no interpreta sus atributos como HTML.

## Importar Shapefile

Coloca todos los componentes en la misma carpeta y con el mismo nombre base:

| Archivo | Contenido |
|---|---|
| `limites.shp` | Geometría |
| `limites.shx` | Índice |
| `limites.dbf` | Atributos |
| `limites.prj` | Sistema de referencia |
| `limites.cpg` | Codificación de texto, si está disponible |

```bash
python manage.py import-vector --input "D:/capas/limites.shp" --id departamentos --title "Departamentos" --attribution "Fuente y versión"
```

La conversión la realiza Python/Fiona. El navegador recibe GeoJSON, no el conjunto de archivos Shapefile. Si falta `.prj`, define el CRS correcto en tu SIG antes de importar; el código no lo adivina por la apariencia de las coordenadas.

## Importar GeoPackage

```bash
python manage.py import-vector --input "D:/capas/cartografia.gpkg" --layer cuencas --id cuencas --title "Cuencas" --attribution "Fuente y versión"
```

`--layer` es el nombre interno dentro del GeoPackage. `--id` es la clave que utilizará el portal. Mantén claves estables si vas a reemplazar una capa.

## Configurar FTP o FTPS

Edita `.env`:

```ini
FTP_HOST=ftp.ejemplo.gob.pe
FTP_PORT=21
FTP_USER=usuario
FTP_PASSWORD=contraseña
FTP_TLS=true
FTP_REMOTE_DIR=/cartografia/limites
FTP_PATTERN=*.zip
```

El host anterior es un ejemplo y debe reemplazarse. No incluye credenciales ni conexión a un FTP institucional específico. `FTP_TLS=true` implementa FTPS explícito con verificación de certificado y protección del canal de datos. Para un servidor que solo admita FTP tradicional, configura `FTP_TLS=false`; sus credenciales viajarán sin cifrado. FTP/FTPS y SFTP son protocolos distintos: este adaptador no implementa SFTP ni FTPS implícito de puerto 990.

```bash
python manage.py fetch-ftp
```

El comando imprime las rutas descargadas dentro de `data/incoming/ftp_<identificador>/`. Usa ese identificador real en los siguientes comandos:

```bash
python manage.py extract-zip --input "data/incoming/ftp_ABC/limites.zip" --output "data/incoming/limites_extraidos"
python manage.py import-vector --input "data/incoming/limites_extraidos/limites.shp" --id departamentos --title "Departamentos" --attribution "Servidor institucional, versión y fecha"
```

Para un GeoJSON descargado no necesitas extraer:

```bash
python manage.py fetch-ftp --pattern "*.geojson"
python manage.py import-vector --input "data/incoming/ftp_ABC/peru.geojson" --id peru --title "Límite nacional" --attribution "Fuente y fecha"
```

Descarga y publicación son pasos separados. Así puedes revisar el contenido, el CRS y los nombres antes de reemplazar una capa. El módulo descarga en binario, usa nombres locales controlados y escribe temporalmente `.part`. El extractor limita tamaño y cantidad de archivos y rechaza rutas que salgan del directorio destino.

Para recibir Shapefiles sin ZIP, descarga todos sus componentes: ajusta `FTP_PATTERN=*` a una carpeta específica de límites o realiza varias descargas con el patrón adecuado. Un patrón `*.shp` por sí solo no traerá los archivos acompañantes.

## Actualizar la visualización

1. Ejecuta el importador.
2. Pulsa **Actualizar catálogo** en el visor. Aparecerán capas nuevas.
3. Abre el selector de capas debajo del zoom. Actualizar el catálogo también renueva las geometrías reemplazadas.
4. Si cambiaste `peru`, vuelve a procesar las fechas cuyos rásteres deban usar la nueva máscara.

Para datos vectoriales muy detallados, simplifica una copia exclusivamente para visualización y conserva el original para cálculos. La implementación sirve GeoJSON completo; miles de polígonos complejos pueden justificar teselas vectoriales en una fase posterior.
