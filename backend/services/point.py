"""Consulta del píxel fuente, independiente de colores y reproyección visual."""
import math
import rasterio
from rasterio.warp import transform
from rasterio.windows import Window
from ..core.catalog import raster


def validate_point(lat, lon):
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Latitud o longitud fuera de rango')


def query_point(layer, day, lat, lon):
    validate_point(lat, lon)
    path, meta = raster(layer, day)
    result = {'layer': layer, 'date': day, 'lat': lat, 'lon': lon,
              'value': None, 'units': meta['units'], 'status': 'no_data',
              'is_demo': meta.get('is_demo', False)}
    sample = sample_point(path, lat, lon)
    if sample is not None:
        value, row, col = sample
        result.update(value=value, status='ok', row=row, col=col)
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
            return round(float(value), 6), row, col
    return None
