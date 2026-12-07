"""Teselas PNG 256×256; reproyección solo para visualización."""
from functools import lru_cache
from io import BytesIO
from threading import BoundedSemaphore
import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling
from PIL import Image
from ..core.catalog import raster
from ..core.palettes import PALETTES, colorize

LIMIT = 20037508.342789244
WORKERS = BoundedSemaphore(4)


@lru_cache(maxsize=64)
def percentile_thresholds(path, revision):
    with rasterio.open(path) as src:
        values = src.read(1, masked=True).compressed()
    values = values[np.isfinite(values)]
    breaks = PALETTES['percentiles']['breaks'][1:-1]
    return np.percentile(values, breaks) if values.size else np.full(len(breaks), np.nan)


def tile(layer, day, z, x, y, palette='suelo', vmin=0.0, vmax=0.6):
    if not 0 <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise ValueError('Tesela fuera de rango')
    path, _ = raster(layer, day)
    return render(str(path), path.stat().st_mtime_ns, z, x, y, palette, vmin, vmax)


def project_tile(src, bounds):
    destination = np.full((256, 256), np.nan, dtype='float32')
    reproject(source=rasterio.band(src, 1), destination=destination,
              src_transform=src.transform, src_crs=src.crs, src_nodata=src.nodata,
              dst_transform=from_bounds(*bounds, 256, 256),
              dst_crs='EPSG:3857', dst_nodata=np.nan,
              resampling=Resampling.nearest, num_threads=1)
    return destination


def png(pixels):
    stream = BytesIO()
    Image.fromarray(pixels).save(stream, format='PNG')
    return stream.getvalue()


def tile_bounds(z, x, y):
    size = 2 * LIMIT / 2**z
    west, north = -LIMIT + x*size, LIMIT-y*size
    return west, north-size, west+size, north


@lru_cache(maxsize=256)
def render(path, revision, z, x, y, palette, vmin, vmax):
    with WORKERS, rasterio.open(path) as src:
        destination = project_tile(src, tile_bounds(z, x, y))
        thresholds = percentile_thresholds(path, revision) if palette == 'percentiles' else None
    return png(colorize(destination, palette, vmin, vmax, thresholds))


@lru_cache(maxsize=256)
def render_anomaly(path, revision, previous_path, previous_revision, z, x, y):
    bounds = tile_bounds(z, x, y)
    with WORKERS, rasterio.open(path) as src, rasterio.open(previous_path) as previous:
        difference = project_tile(src, bounds) - project_tile(previous, bounds)
    valid = np.isfinite(difference)
    pixels = np.zeros((*difference.shape, 4), dtype=np.uint8)
    for channel, colors in enumerate(((166, 246, 33), (67, 245, 102), (26, 239, 172))):
        pixels[..., channel][valid] = np.interp(difference[valid], [-0.1, 0, 0.1], colors)
    pixels[..., 3][valid] = 255
    return png(pixels)
