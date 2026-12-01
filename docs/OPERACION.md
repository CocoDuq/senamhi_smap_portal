# Operación y despliegue

## Desarrollo local

Ejecuta desde la raíz y mantén el servidor abierto:

```bash
python manage.py serve
```

Los cambios en HTML/CSS/JS se ven al recargar la página. Los cambios en Python, `.env` o el registro de módulos requieren reiniciar el proceso. Publicar un ráster no requiere reiniciar: pulsa Actualizar catálogo. Las capas vectoriales reemplazadas y las descripciones de productos se renuevan al actualizar el catálogo.

## Windows: actualización diaria

En el Programador de tareas crea una tarea diaria, por ejemplo a las 07:00 hora de Lima.

| Campo | Ejemplo que debes adaptar |
|---|---|
| Programa | `D:\PortalSMAP\.venv\Scripts\python.exe` |
| Argumentos | `-m scripts.update_recent --days 7 --lag 3` |
| Iniciar en | `D:\PortalSMAP` |

Primero ejecuta manualmente esa misma orden con tus credenciales. La tarea de actualización es independiente del servidor web. `--lag 3` selecciona como fecha final hoy menos tres días; no es una afirmación de latencia fija. Amplía la ventana si esperas interrupciones mayores de una semana.

Para guardar logs en Windows puedes crear un `.bat` con la ruta real del proyecto:

```bat
@echo off
cd /d D:\PortalSMAP
if not exist logs mkdir logs
.venv\Scripts\python.exe -m scripts.update_recent --days 7 --lag 3 >> logs\update.log 2>&1
exit /b %errorlevel%
```

## Linux: cron

Ejemplo de crontab; las rutas y el horario deben adaptarse al servidor:

```cron
CRON_TZ=America/Lima
0 7 * * * cd /srv/senamhi-smap && /srv/senamhi-smap/.venv/bin/python -m scripts.update_recent --days 7 --lag 3 >> /srv/senamhi-smap/logs/update.log 2>&1
```

Crea `logs/` previamente. Algunos cron no admiten `CRON_TZ`; en ese caso ajusta el horario a la zona horaria del servicio. El procesamiento utiliza `TIMEZONE=America/Lima` independientemente de la zona del reloj del sistema.

La actualización omite las fechas existentes. No vuelve a comprobar revisiones NASA de fechas ya publicadas: usa `--force` cuando decidas incorporar un reprocesamiento. Revisa los fallos y conserva la procedencia del producto utilizado.

## Servicio persistente y publicación

`deploy/senamhi-smap.service.example` es una plantilla systemd. `deploy/nginx.conf.example` muestra un proxy inverso delante del servidor local. Adapta usuario, rutas y dominio. Configura certificado HTTPS en tu infraestructura antes de exponer el servicio públicamente.

El backend escucha por defecto solo en `127.0.0.1`. Para una prueba en red local puedes usar `HOST=0.0.0.0` y acceder desde otra máquina a la IP del servidor, con las reglas de red apropiadas. No uses `0.0.0.0` como URL del navegador.

El servidor estándar permite un piloto funcional; no se ha dimensionado para tráfico público alto. La renderización tiene concurrencia limitada y caché en memoria. Para más demanda puedes preproducir teselas, usar un servicio especializado que lea COG o incorporar trabajadores dedicados. Ese cambio no obliga a reescribir los importadores ni los cálculos.

## Persistencia y copias

El visor abre la última fecha publicada del producto seleccionado. En Análisis temporal, cualquier intervalo de hasta 90 días calendario se puede consultar. Para SMAP L4, el servidor reutiliza los GeoTIFF ya disponibles y consulta Earthdata para las fechas que falten. «Solo visualizar la serie temporal» lee la celda solicitada en los granulados HDF5 mediante acceso remoto. «Incorporar las capas diarias al monitoreo» procesa los mapas y reemplaza el periodo anterior de la sesión una vez que el nuevo termina. Los días sin datos aparecen vacíos en el gráfico y en el CSV. El servidor admite un trabajo temporal en curso a la vez. Las capas incorporadas son temporales y se pierden al reiniciar el servicio.

La compilación de prueba (`scripts/build_preview.py`) publica solo el día completo más reciente que encuentre. Para que el historial sobreviva a reinicios o despliegues, conserva `catalog.sqlite` y los GeoTIFF correspondientes en un `DATA_DIR` persistente o restaura el conjunto desde un respaldo antes de iniciar el visor. La instalación de prueba con disco efímero solo dispondrá de las fechas incluidas en su compilación.

Respalda el catálogo junto con todos los archivos que referencia. Un SQLite copiado mientras está activo debe guardarse con su API de backup, no copiando solo el archivo principal y olvidando el WAL. Ejemplo:

```python
import sqlite3
from pathlib import Path
from backend.core.config import DATA

backup = Path('backups')
backup.mkdir(exist_ok=True)
with sqlite3.connect(DATA/'catalog.sqlite') as source:
    with sqlite3.connect(backup/'catalog.sqlite') as target:
        source.backup(target)
```

Los COG publicados tienen nombres de revisión inmutables. Reprocesar una fecha cambia su registro y conserva el archivo anterior. Estos archivos antiguos pueden retirarse en una operación de mantenimiento después de respaldar y verificar que ya no estén referenciados; no borres toda la carpeta `processed/` como forma de limpiar caché.

El `.env`, el catálogo y los rásteres están fuera de `frontend/` y no se sirven como archivos estáticos. Solo se exponen las rutas de consulta implementadas.

## Diagnóstico

| Síntoma | Revisión |
|---|---|
| No inicia Python | Confirma versión y entorno virtual; instala `requirements.txt` |
| Error compilando GDAL/Rasterio | Usa Python de 64 bits con wheel disponible; actualiza pip. Si tu plataforma no tiene wheel, prepara un entorno geoespacial compatible |
| Página en blanco al abrir HTML | Inicia `manage.py serve` y abre la URL HTTP |
| Catálogo vacío | Ejecuta `manage.py demo` o importa una capa |
| No aparece un GeoTIFF copiado | Ejecuta `import-raster`; copiar sin registrar no publica |
| Popup Sin datos | Revisa fecha, coordenadas, máscara nacional y cobertura temporal |
| Coordenada en otro lugar | Comprueba latitud/longitud, signos y CRS WGS84 |
| Colores muy uniformes | Ajusta mínimo/máximo dentro de [0,1]; no modifica los valores |
| No aparece el mapa base | Verifica Internet o configura un proveedor autorizado; el ráster local puede seguir visible |
| Fuente de datos no disponible hoy | Revisa latencia, intervalos completos y última fecha efectivamente publicada |
| FTP 530 o error TLS | Revisa usuario, contraseña, protocolo, certificado y reglas de red; FTPS explícito no es SFTP |
| Shapefile no abre | Reúne componentes y verifica `.prj` y codificación |
| HDF5 de tamaño distinto | El lector admite el global original; importa tu recorte como GeoTIFF |
| Existe update.lock | Confirma si hay una actualización activa; elimina el bloqueo solo si quedó huérfano |
| Nueva geometría no cambia máscara antigua | Reprocesa o reimporta los rásteres afectados |

## Validación realizada

Se verificaron 15 pruebas automáticas de procesamiento y API con datos temporales. El flujo HDF5 se ejercitó con fixtures dispersos de las dimensiones globales del producto, sin descargar observaciones reales. No se verificaron tus credenciales Earthdata, tu servidor FTP, una instalación Windows ni la capacidad bajo carga. El archivo `VALIDACION.md` registra el alcance final de la revisión del paquete.
