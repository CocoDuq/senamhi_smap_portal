"""SPL4SMGP v8 HDF5 global → subconjunto de Perú sin remuestreo espacial."""
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import h5py
import numpy as np
from rasterio.transform import Affine
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds, transform as window_transform
from ..core.config import DATA, TIMEZONE
from ..processing.daily import day_window, overlap_hours, weighted_daily
from ..processing.rasters import clip_array, publish_array

FILE_PATTERN = re.compile(r'SMAP_L4_SM_gph_(\d{8}T\d{6})_(Vv\d{4})_(\d+)\.h5$')
# EASE-Grid 2.0 M09: la extensión y las dimensiones fijan el tamaño real
# (~9008.055 m). No se asigna un píxel de 9000 m arbitrariamente.
GRID_SHAPE = (1624, 3856)
GLOBAL_TRANSFORM = Affine(34735060.890323/3856, 0, -17367530.4451615,
                          0, -14629081.6612772/1624, 7314540.8306386)
PERU_BBOX = (-82.0, -19.0, -68.0, 0.5)


def file_info(path):
    match = FILE_PATTERN.fullmatch(Path(path).name)
    if not match:
        raise ValueError('Nombre no corresponde a un granulado SPL4SMGP global')
    center = datetime.strptime(match[1], '%Y%m%dT%H%M%S').replace(tzinfo=timezone.utc)
    return center, match[2], int(match[3])


def selected_files(folder, start, end, version='008'):
    selected = {}
    major = int(version)
    for path in sorted(Path(folder).rglob('*.h5')):
        try:
            center, science, generation = file_info(path)
        except ValueError:
            continue
        if int(science[2]) != major or not overlap_hours(center, start, end):
            continue
        key = (science, generation)
        if center in selected and key == selected[center][0]:
            raise ValueError(f'Granulado duplicado en dos carpetas: {path.name}')
        if center not in selected or key > selected[center][0]:
            selected[center] = (key, path)
    return [(center, item[1]) for center, item in sorted(selected.items())]


def read_subset(path, variable='sm_surface'):
    if variable not in ('sm_surface', 'sm_rootzone'):
        raise ValueError('Variable SMAP no implementada')
    west, south, east, north = transform_bounds('EPSG:4326', 'EPSG:6933', *PERU_BBOX)
    window = from_bounds(west, south, east, north, GLOBAL_TRANSFORM)
    col0, row0 = int(np.floor(window.col_off)), int(np.floor(window.row_off))
    col1 = int(np.ceil(window.col_off+window.width))
    row1 = int(np.ceil(window.row_off+window.height))
    window = Window(col0, row0, col1-col0, row1-row0)
    affine = window_transform(window, GLOBAL_TRANSFORM)
    with h5py.File(path, 'r') as file:
        key = 'Geophysical_Data/' + variable
        if key not in file:
            raise ValueError(f'{key} no existe en {Path(path).name}')
        dataset = file[key]
        if dataset.shape != GRID_SHAPE:
            raise ValueError('Se esperaba HDF5 global 1624×3856. Para archivos recortados usar GeoTIFF importado con su CRS.')
        # Verifica la geolocalización real antes de aplicar la malla conocida.
        if 'cell_lon' not in file or 'cell_lat' not in file:
            raise ValueError('Faltan coordenadas cell_lon/cell_lat del producto global')
        from pyproj import Transformer
        check = Transformer.from_crs(6933, 4326, always_xy=True)
        cx, cy = affine * (0.5, 0.5)
        lon, lat = check.transform(cx, cy)
        if abs(float(file['cell_lon'][row0, col0])-lon) > 0.002 or abs(float(file['cell_lat'][row0, col0])-lat) > 0.002:
            raise ValueError('Geolocalización HDF5 incompatible con EASE2 M09')
        values = dataset[row0:row1, col0:col1].astype('float32')
        fill = dataset.attrs.get('_FillValue', -9999)
        values[values == float(np.asarray(fill).reshape(-1)[0])] = np.nan
        # SPL4SMGP sm_surface y sm_rootzone ya están en m³/m³.
        if float(dataset.attrs.get('scale_factor', 1)) != 1 or float(dataset.attrs.get('add_offset', 0)) != 0:
            raise ValueError('Escalamiento HDF5 inesperado; revisar la versión del producto')
        values[(values < 0) | (values > 1) | ~np.isfinite(values)] = np.nan
    return values, affine


def authenticate():
    import earthaccess
    start, end = day_window(day, tz)
    if os.getenv('EARTHDATA_USERNAME'):
        auth = earthaccess.login(strategy='environment')
    else:
        auth = earthaccess.login()
    if not auth.authenticated:
        raise ValueError('No se pudo autenticar con Earthdata')
    return earthaccess


def search_granules(earthaccess, start, end):
    # Búsqueda acolchada: CMR puede indexar intervalos por centro o cobertura.
    return earthaccess.search_data(
        short_name='SPL4SMGP', version=os.getenv('SMAP_VERSION', '008'),
        temporal=((start-timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  (end+timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ')),
        bounding_box=PERU_BBOX, count=-1)


def download_day(day, tz=TIMEZONE, folder=None):
    earthaccess = authenticate()
    start, end = day_window(day, tz)
    folder = folder if folder is not None else DATA / 'raw' / 'smap_l4'
    folder.mkdir(parents=True, exist_ok=True)
    results = search_granules(earthaccess, start, end)
    if not results:
        raise ValueError('NASA no devolvió granulados: revisar fecha, latencia y versión')
    # Se descargan granulados globales. El bbox filtra archivos, NO recorta sus bytes.
    earthaccess.download(results, local_path=str(folder), threads=2)
    return folder


def process_day(day, folder, boundary, variable='sm_surface', tz=TIMEZONE, min_coverage=None, publish=publish_array):
    if variable not in ('sm_surface', 'sm_rootzone'):
        raise ValueError('Variable no soportada')
    coverage = float(os.getenv('MIN_DAILY_COVERAGE', '1.0')) if min_coverage is None else min_coverage
    if not 0 < coverage <= 1:
        raise ValueError('La cobertura mínima debe estar en (0,1]')
    start, end = day_window(day, tz)
    files = selected_files(folder, start, end, os.getenv('SMAP_VERSION', '008'))
    if not files:
        raise ValueError('No hay granulados locales para ese día')
    science_versions = {file_info(path)[1] for _, path in files}
    if len(science_versions) != 1:
        raise ValueError('Hay versiones científicas distintas dentro del día; homogeneizar antes de publicar')
    holder = {}
    def samples():
        for center, path in files:
            values, affine = read_subset(path, variable)
            if 'affine' in holder and affine != holder['affine']:
                raise ValueError('Las mallas espaciales no coinciden')
            holder['affine'] = affine
            yield center, values
    values, hours, intervals = weighted_daily(samples(), start, end, coverage)
    affine = holder['affine']
    values = clip_array(values, affine, 'EPSG:6933', boundary)
    valid = np.isfinite(values)
    metadata = {'title': 'SMAP L4 · ' + ('superficie' if variable == 'sm_surface' else 'zona radicular'),
                'product': 'SPL4SMGP', 'version': os.getenv('SMAP_VERSION', '008'),
                'science_version': next(iter(science_versions)), 'variable': variable,
                'units': 'm3/m3', 'depth': '0–5 cm' if variable == 'sm_surface' else '0–100 cm',
                'timezone': tz, 'utc_start': start.isoformat(), 'utc_end': end.isoformat(),
                'aggregation': 'Media ponderada por solapamiento de intervalos de 3 h; aproximación uniforme dentro del intervalo',
                'is_demo': False, 'min_coverage': coverage,
                'minimum_valid_hours': float(hours[valid].min()) if valid.any() else 0,
                'intervals': intervals, 'sources': [p.name for _, p in files],
                'default_range': [0, 1], 'palette': 'suelo'}
    layer = 'smap_l4_surface' if variable == 'sm_surface' else 'smap_l4_rootzone'
    return publish(values, affine, 'EPSG:6933', layer, day, metadata)
