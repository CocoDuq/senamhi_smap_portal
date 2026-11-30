"""La demostración no contiene observaciones SMAP ni valores de SENAMHI."""
from datetime import date, timedelta
import numpy as np
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from backend.core import catalog
from backend.core.config import DATA, ROOT
from backend.processing.rasters import clip_array, publish_array
from backend.processing.vectors import import_vector


def create_demo():
    boundary = DATA/'vectors'/'peru.geojson'
    if not boundary.exists():
        boundary = ROOT/'data'/'vectors'/'peru.geojson'
    if not boundary.exists():
        raise FileNotFoundError('Falta el límite de ejemplo. Importar un polígono de Perú.')
    if not any(v['id'] == 'peru' for v in catalog.vectors()):
        import_vector(boundary, 'peru', 'Perú · límite de referencia',
                      'geoBoundaries gbOpen PER ADM0 · fuente original: dominio público · límite de referencia, no oficial')
    boundary = catalog.vector_path('peru')
    west, south, east, north = transform_bounds('EPSG:4326', 'EPSG:6933', -82, -19, -68, 0.5)
    cell = 9008.055210146
    rows, cols = int(np.ceil((north-south)/cell)), int(np.ceil((east-west)/cell))
    affine = from_origin(west, north, cell, cell)
    yy, xx = np.mgrid[0:rows, 0:cols]
    for index in range(6):
        day = (date(2026, 11, 20)+timedelta(days=index)).isoformat()
        values = np.clip(0.08+0.33*xx/cols+0.07*np.cos(yy/28)+0.015*index, 0.03, 0.65)
        values = clip_array(values.astype('float32'), affine, 'EPSG:6933', boundary)
        publish_array(values, affine, 'EPSG:6933', 'demo_surface', day,
                      {'title': 'DEMOSTRACIÓN · humedad superficial', 'product': 'Sintético',
                       'units': 'm3/m3', 'depth': 'Ejemplo 0–5 cm', 'timezone': 'America/Lima',
                       'is_demo': True, 'aggregation': 'Campo artificial para probar el visor',
                       'default_range': [0, 1], 'palette': 'suelo'})
    print('Demo creada: 6 fechas sintéticas. Iniciar: python manage.py serve')


if __name__ == '__main__':
    catalog.init()
    create_demo()
