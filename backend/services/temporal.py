"""Trabajos bajo demanda y un periodo cartográfico por sesión del visor."""
import logging
import os
import re
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache, partial
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

import h5py
import numpy as np
from rasterio.features import geometry_mask
from rasterio.transform import rowcol
from rasterio.warp import transform
from rasterio.windows import Window, transform as window_transform

from ..core import catalog
from ..core.config import TIMEZONE, data_path
from ..ingest import smap
from ..processing.daily import day_window, overlap_hours, weighted_daily
from ..processing.rasters import publish_array
from ..processing.vectors import boundary_geometries
from .history import history
from .point import sample_point, validate_point
from .range_file import RangeFile

VARIABLES = {'smap_l4_surface': 'sm_surface', 'smap_l4_rootzone': 'sm_rootzone'}
LOCK = Lock()
JOBS = OrderedDict()
PERIODS = OrderedDict()
LOG = logging.getLogger('portal.temporal')


class Busy(Exception):
    pass


class AnalysisError(ValueError):
    pass


@dataclass(frozen=True)
class GranuleFile:
    url: str
    provider: str


def download_files(earthaccess, files, folder):
    paths = earthaccess.download([file.url for file in files], provider=files[0].provider,
                                 access='https', local_path=folder, threads=min(2, len(files)))
    expected = {Path(urlsplit(file.url).path).name for file in files}
    downloaded = [Path(path) for path in paths if isinstance(path, (str, Path)) and Path(path).is_file()]
    if {path.name for path in downloaded} != expected:
        raise OSError('Faltan archivos HDF5 en la descarga')
    return downloaded


def access_status(error):
    for cause in (error, error.__cause__, error.__context__):
        if cause is None:
            continue
        response = getattr(cause, 'response', None)
        code = getattr(response, 'status_code', None) or getattr(cause, 'status', None)
        if code is None:
            found = re.search(r'Status code:\s*([45]\d\d)', str(cause), re.IGNORECASE)
            code = int(found[1]) if found else None
        if isinstance(code, int):
            return code
    return None


def download_error(error):
    status = access_status(error)
    LOG.warning('Descarga de granulado SMAP fallida: %s (HTTP %s)', type(error).__name__, status or 'sin código')
    if status in (401, 403) or type(error).__name__ == 'EulaNotAccepted':
        return AnalysisError('NSIDC denegó el acceso a los archivos SMAP. Verifica que la cuenta Earthdata del servidor tenga acceso autorizado al producto.')
    suffix = f' (HTTP {status})' if status else ''
    return AnalysisError(f'No se pudo descargar el archivo SMAP por HTTPS{suffix}. Inténtalo de nuevo.')


def validate_scope(scope):
    if not isinstance(scope, str) or not re.fullmatch(r'[0-9a-f]{32}', scope):
        raise ValueError('Sesión del visor inválida')


def loaded_records(scope, layer):
    with LOCK:
        period = PERIODS.get(scope)
        return period[1] if period and period[0] == layer else {}


def visible_layers(scope):
    layers = catalog.layers()
    today = datetime.now(ZoneInfo(TIMEZONE)).date().isoformat()
    for layer in layers:
        recent = [day for day in layer['dates'] if day <= today][-7:] or layer['dates'][-1:]
        previous = (date.fromisoformat(recent[0]) - timedelta(days=1)).isoformat()
        layer['recent'] = {
            'start': recent[0], 'end': recent[-1],
            'metadata': {day: layer['metadata_by_date'][day] for day in recent},
            'previous_metadata': layer['metadata_by_date'].get(previous),
        }
    with LOCK:
        period = PERIODS.get(scope)
    if period is None:
        return layers
    layer_id, records, _ = period
    for layer in layers:
        latest = layer['recent']['end']
        metadata = {latest: layer['metadata_by_date'][latest]}
        if layer['id'] == layer_id:
            metadata.update({day: item[1] for day, item in records.items()})
        layer['dates'] = sorted(metadata)
        metadata[latest] = layer['metadata_by_date'][latest]
        layer['metadata_by_date'] = metadata
        layer['latest_daily'] = latest
        layer['period_active'] = layer['id'] == layer_id and bool(records)
    return layers


def replace_period(scope, layer, records, directory):
    previous = PERIODS.pop(scope, None)
    PERIODS[scope] = (layer, records, directory)
    if previous and previous[2]:
        previous[2].cleanup()
    if len(PERIODS) > 8:
        in_use = {job['scope'] for job in JOBS.values() if job['state'] == 'running'}
        oldest = next(candidate for candidate in PERIODS if candidate not in in_use and candidate != scope)
        _, _, expired = PERIODS.pop(oldest)
        if expired:
            expired.cleanup()


def clear_period(scope):
    validate_scope(scope)
    with LOCK:
        if any(job['scope'] == scope and job['state'] == 'running' for job in JOBS.values()):
            raise Busy('Hay un periodo en proceso. Espera a que termine para retirarlo.')
        replace_period(scope, None, {}, None)


def submit(scope, layer, start, end, lat, lon, publish, request_id=None):
    validate_scope(scope)
    if request_id is not None:
        validate_scope(request_id)
    validate_point(lat, lon)
    entries = history(layer, start, end)
    products = catalog.layers()
    product = next((item for item in products if item['id'] == layer), None)
    if product is None:
        raise ValueError('Producto sin datos publicados')
    records = {day: (data_path(path), product['metadata_by_date'][day]) for day, path in entries if path}
    dates = tuple(day for day, _ in entries)
    with LOCK:
        if request_id is not None:
            for job_id, job in JOBS.items():
                if job['scope'] == scope and job['request_id'] == request_id:
                    return job_id
        period = PERIODS.get(scope)
        if period and period[0] == layer:
            records.update({day: period[1][day] for day in dates if day not in records and day in period[1]})
        key = (scope, layer, start, end, lat, lon, publish, tuple((d, str(p)) for d, (p, _) in sorted(records.items())))
        for job_id, job in JOBS.items():
            if job['key'] == key and (job['state'] == 'running' or (
                    not publish and job['state'] == 'done' and monotonic() - job['finished'] < 600)):
                return job_id
        if any(job['state'] == 'running' for job in JOBS.values()):
            raise Busy('Hay otro análisis en proceso. Intenta nuevamente cuando termine.')
        if len(JOBS) >= 32:
            JOBS.popitem(last=False)
        job_id = uuid4().hex
        JOBS[job_id] = {'scope': scope, 'request_id': request_id, 'key': key, 'publish': publish,
                        'state': 'running', 'processed': 0, 'total': len(dates)}
        Thread(target=run_job, args=(job_id, scope, layer, dates, records, lat, lon, publish), daemon=True).start()
        return job_id


def job_status(scope, job_id):
    validate_scope(scope)
    with LOCK:
        job = JOBS.get(job_id)
        if not job or job['scope'] != scope:
            raise FileNotFoundError('No hay análisis con ese identificador')
        return {key: job[key] for key in ('state', 'processed', 'total', 'rows', 'error') if key in job}


def run_job(job_id, scope, layer, dates, records, lat, lon, publish):
    directory = None
    try:
        directory = TemporaryDirectory(prefix='athena-period-', ignore_cleanup_errors=True) if publish else None
        def progress(count):
            with LOCK:
                JOBS[job_id]['processed'] = count
        rows, produced = compute_series(layer, dates, records, lat, lon, directory, progress)
        with LOCK:
            if publish and produced:
                replace_period(scope, layer, produced, directory)
                directory = None
            elif publish:
                raise AnalysisError('No hay días disponibles para incorporar al monitoreo. Se conservó el periodo anterior.')
            JOBS[job_id].update(state='done', rows=rows, finished=monotonic())
    except Exception as exc:
        LOG.warning('Falló el análisis temporal %s (%s, %s a %s): %s',
                    job_id, layer, dates[0], dates[-1], type(exc).__name__)
        message = str(exc) if isinstance(exc, AnalysisError) else 'No se pudo completar el análisis. Revisa el acceso a Earthdata e inténtalo de nuevo.'
        with LOCK:
            JOBS[job_id].update(state='error', error=message)
    finally:
        if directory:
            directory.cleanup()


def granule_index(earthaccess, start, end):
    selected = {}
    major = int(os.getenv('SMAP_VERSION', '008'))
    for granule in smap.search_granules(earthaccess, start, end):
        for link in granule.data_links(access='https'):
            source = urlsplit(link)
            if source.scheme != 'https' or 'opendap' in (source.netloc + source.path).lower():
                continue
            try:
                center, science, generation = smap.file_info(source.path)
            except ValueError:
                continue
            key = science, generation
            if int(science[2]) == major and (center not in selected or key > selected[center][0]):
                selected[center] = (key, GranuleFile(link, granule['meta']['provider-id']))
            break
    return sorted(selected.items())


def compute_series(layer, dates, records, lat, lon, directory, progress):
    produced = {}
    rows = []
    variable = VARIABLES.get(layer)
    missing = [day for day in dates if day not in records]
    earthaccess, indexed, cell = None, [], None
    if variable and missing:
        boundary = catalog.vector_path('peru')
        cell = point_cell(boundary, lat, lon)
        if directory or cell is not None:
            try:
                earthaccess = smap.authenticate()
            except Exception as exc:
                LOG.warning('Autenticación del análisis con Earthdata: %s', type(exc).__name__)
                raise AnalysisError('No se pudo autenticar el servicio con Earthdata. Revisa las credenciales configuradas en el servidor.') from exc
            try:
                indexed = granule_index(earthaccess, day_window(missing[0], TIMEZONE)[0], day_window(missing[-1], TIMEZONE)[1])
            except Exception as exc:
                LOG.warning('Búsqueda de granulados SMAP: %s', type(exc).__name__)
                raise AnalysisError('No se pudo consultar el catálogo de SMAP en Earthdata. Inténtalo de nuevo.') from exc
    lookup = {center: granule for center, (_, granule) in indexed}
    stream_cell = lru_cache(maxsize=16)(lambda center: read_remote_cell(earthaccess, variable, cell, lookup[center]))
    coverage = float(os.getenv('MIN_DAILY_COVERAGE', '1.0'))
    for day in dates:
        value = None
        if day in records:
            path, metadata = records[day]
            if directory:
                # Copia la capa en esta sesión sin depender del periodo anterior.
                target = Path(directory.name) / f'{day}.tif'
                copyfile(path, target)
                produced[day] = (target, metadata)
            point = sample_point(path, lat, lon)
            value = point[0] if point else None
        elif indexed:
            start, end = day_window(day, TIMEZONE)
            granules = [(center, key, granule) for center, (key, granule) in indexed if overlap_hours(center, start, end)]
            hours = sum(overlap_hours(center, start, end) for center, _, _ in granules)
            if granules and len({key[0] for _, key, _ in granules}) == 1 and hours >= (end - start).total_seconds() / 3600 * coverage - 1e-8:
                if directory:
                    with TemporaryDirectory(prefix='athena-raw-') as raw:
                        try:
                            download_files(earthaccess, [g for _, _, g in granules], raw)
                        except Exception as exc:
                            raise download_error(exc) from exc
                        def register(_layer, date, path, metadata):
                            produced[date] = (path, metadata)
                        publish = partial(publish_array, folder=Path(directory.name), register=register)
                        try:
                            path = smap.process_day(day, Path(raw), boundary, variable=variable, publish=publish)
                        except ValueError as exc:
                            if str(exc) != 'No existen píxeles válidos para publicar':
                                raise
                        else:
                            point = sample_point(path, lat, lon)
                            value = point[0] if point else None
                elif cell is not None:
                    # Las horas que cruzan medianoche reutilizan el mismo valor del granulado.
                    samples = ((center, stream_cell(center)) for center, _, _ in granules)
                    mean, _, _ = weighted_daily(samples, start, end, coverage)
                    value = float(mean) if np.isfinite(mean) else None
        rows.append({'date': day, 'value': round(value, 6) if value is not None else None})
        progress(len(rows))
    return rows, produced


def point_cell(boundary, lat, lon):
    xs, ys = transform('EPSG:4326', 'EPSG:6933', [lon], [lat])
    row, col = rowcol(smap.GLOBAL_TRANSFORM, xs[0], ys[0])
    if not (0 <= row < smap.GRID_SHAPE[0] and 0 <= col < smap.GRID_SHAPE[1]):
        return None
    affine = window_transform(Window(col, row, 1, 1), smap.GLOBAL_TRANSFORM)
    inside = geometry_mask(boundary_geometries(boundary, 'EPSG:6933'), (1, 1), affine, invert=True)
    return (row, col) if inside[0, 0] else None


def read_remote_cell(earthaccess, variable, cell, granule):
    try:
        [remote] = earthaccess.open([granule.url], provider=granule.provider, access='https',
                                    open_kwargs={'block_size': 262144, 'cache_type': 'blockcache'})
        with remote:
            if remote.seekable():
                return read_cell(remote, variable, cell)
    except AnalysisError:
        raise
    except Exception as exc:
        LOG.warning('Lectura SMAP con Earthaccess.open fallida: %s. Se probarán rangos HTTPS.', type(exc).__name__)
    try:
        with earthaccess.get_requests_https_session() as session, RangeFile(session, granule.url) as remote:
            return read_cell(remote, variable, cell)
    except AnalysisError:
        raise
    except Exception as exc:
        status = access_status(exc)
        LOG.warning('Lectura parcial de SMAP fallida: %s (HTTP %s)', type(exc).__name__, status or 'sin código')
        if status in (401, 403):
            raise AnalysisError('NSIDC denegó la lectura parcial de SMAP. Verifica el acceso de la cuenta Earthdata del servidor.') from exc
        raise AnalysisError('No se pudo leer el píxel por acceso parcial en Earthdata. Inténtalo de nuevo.') from exc


def read_cell(file, variable, cell):
    row, col = cell
    with h5py.File(file, 'r') as source:
        dataset = source[f'Geophysical_Data/{variable}']
        if dataset.shape != smap.GRID_SHAPE or float(dataset.attrs.get('scale_factor', 1)) != 1 or float(dataset.attrs.get('add_offset', 0)) != 0:
            raise AnalysisError('La malla o las unidades del granulado SMAP son incompatibles.')
        value = float(dataset[row, col])
        fill = float(np.asarray(dataset.attrs.get('_FillValue', -9999)).reshape(-1)[0])
        return value if 0 <= value <= 1 and value != fill else np.nan
