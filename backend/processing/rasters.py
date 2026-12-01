"""Contrato común de publicación: GeoTIFF de una banda + ficha del catálogo."""
import os
import uuid
from pathlib import Path
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.features import geometry_mask
from rasterio.shutil import copy as rio_copy
from rasterio.warp import transform_bounds
from ..core.config import DATA
from ..core import catalog
from .vectors import boundary_geometries


def publish_array(values, transform, crs, layer, day, metadata, *, folder=None, register=catalog.publish):
    catalog.validate_id(layer)
    catalog.validate_date(day)
    values = np.asarray(values, dtype='float32')
    if values.ndim != 2 or not np.isfinite(values).any():
        raise ValueError('No existen píxeles válidos para publicar')
    if metadata.get('units') != 'm3/m3':
        raise ValueError('Esta versión del visor requiere units=m3/m3')
    finite = values[np.isfinite(values)]
    if finite.min() < 0 or finite.max() > 1:
        raise ValueError('Humedad volumétrica fuera de [0,1]')
    folder = DATA / 'processed' / layer if folder is None else folder
    folder.mkdir(parents=True, exist_ok=True)
    revision = uuid.uuid4().hex
    target = folder / f'{day}_{revision[:12]}.tif'
    temporary = folder / f'.{revision}.tif'
    cog_temp = folder / f'.{revision}.cog.tif'
    profile = dict(driver='GTiff', height=values.shape[0], width=values.shape[1], count=1,
                   dtype='float32', crs=crs, transform=transform, nodata=-9999.0,
                   tiled=True, blockxsize=256, blockysize=256, compress='deflate')
    try:
        with rasterio.open(temporary, 'w', **profile) as dst:
            dst.write(np.where(np.isfinite(values), values, -9999.0), 1)
            dst.update_tags(UNITS='m3/m3', DATE=day, PRODUCT=metadata.get('product', ''),
                            IS_DEMO=str(bool(metadata.get('is_demo', False))),
                            TIMEZONE=metadata.get('timezone', 'unspecified'))
        rio_copy(temporary, cog_temp, driver='COG', compress='DEFLATE', blocksize=256,
                 overview_resampling='NEAREST')
        os.replace(cog_temp, target)
        with rasterio.open(target) as src:
            bounds = transform_bounds(src.crs, 'EPSG:4326', *src.bounds, densify_pts=21)
            metadata = {**metadata, 'bounds': list(bounds), 'crs': str(src.crs),
                        'resolution': list(src.res), 'revision': revision,
                        'min': float(finite.min()), 'max': float(finite.max()),
                        'valid_pixels': int(finite.size)}
        register(layer, day, target, metadata)
    finally:
        temporary.unlink(missing_ok=True)
        cog_temp.unlink(missing_ok=True)
    return target


def clip_array(values, transform, crs, boundary):
    geometries = boundary_geometries(boundary, crs)
    inside = geometry_mask(geometries, values.shape, transform, invert=True, all_touched=False)
    return np.where(inside, values, np.nan).astype('float32')


def import_raster(source, layer, day, title, boundary, units='m3m3', band=1,
                  is_demo=False, timezone='unspecified', product='Ráster del usuario'):
    if units not in ('m3m3', 'percent'):
        raise ValueError('units debe ser m3m3 o percent')
    with rasterio.open(source) as src:
        if not src.crs:
            raise ValueError('Ráster sin CRS')
        if not 1 <= band <= src.count:
            raise ValueError('Banda inexistente')
        shapes = boundary_geometries(boundary, src.crs)
        values, affine = mask(src, shapes, crop=True, indexes=band, filled=False)
        values = values.astype('float32').filled(np.nan)
        values = values * src.scales[band-1] + src.offsets[band-1]
        if units == 'percent':
            values /= 100
        bad = np.isfinite(values) & ((values < 0) | (values > 1))
        if bad.any():
            raise ValueError(f'{int(bad.sum())} píxeles fuera de [0,1]; revisar unidades y NoData')
        metadata = {'title': title, 'product': product, 'units': 'm3/m3',
                    'depth': 'Definida por el usuario', 'timezone': timezone,
                    'aggregation': 'Importado; verificar metodología del archivo fuente',
                    'is_demo': is_demo, 'source_name': Path(source).name,
                    'default_range': [0, 1], 'palette': 'suelo'}
        return publish_array(values, affine, src.crs, layer, day, metadata)
