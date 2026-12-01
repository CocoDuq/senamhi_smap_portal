"""Consulta del píxel fuente, independiente de colores y reproyección visual."""
import math
import numpy as np
import rasterio
from rasterio.warp import transform
from rasterio.windows import Window
from ..core.catalog import raster
from ..core.palettes import PALETTES, percentile_class
from .tiles import percentile_thresholds


def validate_point(lat, lon):
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Latitud o longitud fuera de rango')


def query_point(layer, day, lat, lon, percentiles=False, record=None):
    validate_point(lat, lon)
    path, meta = record or raster(layer, day)
    result = {'layer': layer, 'date': day, 'lat': lat, 'lon': lon,
              'value': None, 'units': meta['units'], 'status': 'no_data',
              'is_demo': meta.get('is_demo', False)}
    sample = sample_point(path, lat, lon)
    if sample is not None:
        value, row, col = sample
        result.update(value=round(value, 6), status='ok', row=row, col=col)
        if percentiles:
            thresholds = percentile_thresholds(str(path), path.stat().st_mtime_ns)
            index = int(percentile_class(np.float32(value), thresholds))
            result['percentile_range'] = PALETTES['percentiles']['breaks'][index:index + 2]
    return result


def sample_point(path, lat, lon):
    with rasterio.open(path) as src:
        xs, ys = transform('EPSG:4326', src.crs, [lon], [lat])
        if not (math.isfinite(xs[0]) and math.isfinite(ys[0])):
            return None
        row, col = src.index(xs[0], ys[0])
        if row < 0 or col < 0 or row >= src.height or col >= src.width:
            return None
        value = src.read(1, window=Window(col, row, 1, 1), masked=True)[0, 0]
        if not getattr(value, 'mask', False) and math.isfinite(float(value)):
            return float(value), row, col
    return None
