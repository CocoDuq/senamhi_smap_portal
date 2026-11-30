"""Consulta del píxel fuente, independiente de colores y reproyección visual."""
import math
import rasterio
from rasterio.warp import transform
from rasterio.windows import Window
from ..core.catalog import raster


def query_point(layer, day, lat, lon):
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('Latitud o longitud fuera de rango')
    path, meta = raster(layer, day)
    result = {'layer': layer, 'date': day, 'lat': lat, 'lon': lon,
              'value': None, 'units': meta['units'], 'status': 'no_data',
              'is_demo': meta.get('is_demo', False)}
    with rasterio.open(path) as src:
        xs, ys = transform('EPSG:4326', src.crs, [lon], [lat])
        if not (math.isfinite(xs[0]) and math.isfinite(ys[0])):
            return result
        row, col = src.index(xs[0], ys[0])
        if row < 0 or col < 0 or row >= src.height or col >= src.width:
            return result
        value = src.read(1, window=Window(col, row, 1, 1), masked=True)[0, 0]
        if not getattr(value, 'mask', False) and math.isfinite(float(value)):
            result.update(value=round(float(value), 6), status='ok', row=row, col=col)
    return result
