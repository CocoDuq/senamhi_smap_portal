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


@lru_cache(maxsize=256)
def render(path, revision, z, x, y, palette, vmin, vmax):
    size = 2 * LIMIT / 2**z
    west, north = -LIMIT + x*size, LIMIT-y*size
    destination = np.full((256, 256), np.nan, dtype='float32')
    with WORKERS, rasterio.open(path) as src:
        reproject(source=rasterio.band(src, 1), destination=destination,
                  src_transform=src.transform, src_crs=src.crs, src_nodata=src.nodata,
                  dst_transform=from_bounds(west, north-size, west+size, north, 256, 256),
                  dst_crs='EPSG:3857', dst_nodata=np.nan,
                  resampling=Resampling.nearest, num_threads=1)
        thresholds = percentile_thresholds(path, revision) if palette == 'percentiles' else None
    stream = BytesIO()
    Image.fromarray(colorize(destination, palette, vmin, vmax, thresholds)).save(stream, format='PNG')
    return stream.getvalue()
