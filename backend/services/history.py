"""Series diarias sobre el píxel o el polígono seleccionado."""
from contextlib import closing
from datetime import date, timedelta
from functools import lru_cache
from threading import Lock

import fiona
from fiona.model import to_dict
import numpy as np
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.errors import WindowError
from rasterio.warp import transform_geom

from ..core import catalog
from ..core.config import data_path
from .point import sample_point, validate_point


BOUNDARY_FILES = {'department': 'limite_departamentos.geojson', 'basin': 'cuencas.geojson'}
POINT_HISTORY_LOCKS = tuple(Lock() for _ in range(8))


def period_dates(start, end):
    first = date.fromisoformat(catalog.validate_date(start))
    last = date.fromisoformat(catalog.validate_date(end))
    duration = (last - first).days + 1
    if not 1 <= duration <= 90:
        raise ValueError('El periodo debe incluir entre 1 y 90 días calendario')
    return tuple((first + timedelta(days=offset)).isoformat() for offset in range(duration))


def history(layer, start, end, available=False):
    catalog.validate_id(layer)
    if available:
        catalog.validate_date(start)
        catalog.validate_date(end)
        with closing(catalog.connect()) as db:
            rows = db.execute(
                'SELECT day, path FROM rasters WHERE layer = ? AND day BETWEEN ? AND ? ORDER BY day DESC LIMIT 7',
                (layer, start, end),
            ).fetchall()
        return tuple((row['day'], row['path']) for row in reversed(rows))
    days = period_dates(start, end)
    with closing(catalog.connect()) as db:
        paths = dict(db.execute('SELECT day, path FROM rasters WHERE layer = ? AND day BETWEEN ? AND ?',
                                (layer, start, end)).fetchall())
    return tuple((day, paths.get(day)) for day in days)


def point_history(layer, lat, lon, start, end, available=False):
    validate_point(lat, lon)
    # Las rutas de los COG publicados incluyen una revisión inmutable.
    entries = tuple((day, str(data_path(path)) if path else None) for day, path in history(layer, start, end, available))
    lock = POINT_HISTORY_LOCKS[hash((entries, lat, lon)) % len(POINT_HISTORY_LOCKS)]
    with lock:
        result = cached_point_history(entries, lat, lon)
    return [{'date': day, 'value': value} for day, value in result]


@lru_cache(maxsize=256)
def cached_point_history(entries, lat, lon):
    result = []
    for day, path in entries:
        sample = sample_point(path, lat, lon) if path else None
        result.append((day, round(sample[0], 6) if sample else None))
    return tuple(result)


@lru_cache(maxsize=8)
def boundary_geometry(path, revision, index):
    with fiona.open(path) as source:
        feature = source[index] if 0 <= index < len(source) else None
        if feature is None or not feature.geometry:
            raise FileNotFoundError('No hay geometría para el límite seleccionado')
        return source.crs, to_dict(feature.geometry)


def zone_history(layer, kind, index, start, end, loaded=None, available=False):
    entries = [(day, str(loaded[day][0]) if loaded and day in loaded else path)
               for day, path in history(layer, start, end, available)]
    file = data_path(f'vectors/{BOUNDARY_FILES[kind]}')
    crs, geometry = boundary_geometry(file, file.stat().st_mtime_ns, index)
    grids = {}
    result = []
    for day, path in entries:
        stats = dict.fromkeys(('mean', 'min', 'max', 'median'))
        result.append({'date': day, **stats})
        if not path:
            continue
        with rasterio.open(data_path(path)) as src:
            grid = (src.crs, src.transform, src.width, src.height)
            if grid not in grids:
                projected = transform_geom(crs, src.crs, geometry)
                try:
                    window = geometry_window(src, [projected])
                except WindowError:
                    grids[grid] = None
                else:
                    inside = geometry_mask([projected], out_shape=(int(window.height), int(window.width)),
                                           transform=src.window_transform(window), invert=True)
                    grids[grid] = (window, inside)
            if grids[grid] is not None:
                window, inside = grids[grid]
                data = src.read(1, window=window, masked=True)
                values = data.data[inside & ~np.ma.getmaskarray(data) & np.isfinite(data.data)]
                if values.size:
                    stats.update(mean=float(values.mean(dtype=np.float64)), min=float(values.min()),
                                 max=float(values.max()), median=float(np.median(values)))
        result[-1].update(stats)
    return result
