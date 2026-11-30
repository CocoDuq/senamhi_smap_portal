"""Ejemplo funcional de módulo de cálculo ligero e independiente."""
import numpy as np
import rasterio
from ..core.catalog import raster

INFO = {'id': 'raster_summary', 'title': 'Resumen del ráster', 'endpoint': '/api/modules/raster_summary'}


def summary(params):
    path, meta = raster(params['layer'], params['date'])
    with rasterio.open(path) as src:
        values = src.read(1, masked=True).compressed()
        values = values[np.isfinite(values)]
    return {'count': int(values.size), 'min': float(values.min()), 'max': float(values.max()),
            'mean': float(values.mean()), 'units': meta['units'], 'is_demo': meta.get('is_demo', False),
            'note': 'Media simple de píxeles válidos; no es una media ponderada por área para mallas geográficas.'}


ROUTES = {'/api/modules/raster_summary': summary}
