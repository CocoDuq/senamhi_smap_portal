"""Series diarias sobre el píxel o el polígono seleccionado."""
from contextlib import closing
from functools import lru_cache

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


def history(layer):
    catalog.validate_id(layer)
    with closing(catalog.connect()) as db:
        rows = db.execute('''SELECT day, path FROM rasters WHERE layer = ?
            AND day >= date((SELECT max(day) FROM rasters WHERE layer = ?), '-29 days')
            ORDER BY day''', (layer, layer)).fetchall()
    return rows


def point_history(layer, lat, lon):
    validate_point(lat, lon)
    result = []
    for row in history(layer):
        sample = sample_point(data_path(row['path']), lat, lon)
        result.append({'date': row['day'], 'value': sample[0] if sample else None})
    return result


@lru_cache(maxsize=8)
def boundary_geometry(path, revision, index):
    with fiona.open(path) as source:
        feature = source[index] if 0 <= index < len(source) else None
        if feature is None or not feature.geometry:
            raise FileNotFoundError('No hay geometría para el límite seleccionado')
        return source.crs, to_dict(feature.geometry)


def zone_history(layer, kind, index):
    file = data_path(f'vectors/{BOUNDARY_FILES[kind]}')
    crs, geometry = boundary_geometry(file, file.stat().st_mtime_ns, index)
    grids = {}
    result = []
    for row in history(layer):
        stats = dict.fromkeys(('mean', 'min', 'max', 'median'))
        with rasterio.open(data_path(row['path'])) as src:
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
        result.append({'date': row['day'], **stats})
    return result
