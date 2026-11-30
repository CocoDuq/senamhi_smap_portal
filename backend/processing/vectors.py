"""SHAPE/GPKG/GeoJSON → GeoJSON WGS84. Las cargas se hacen por CLI."""
import json
import os
import stat
import uuid
import zipfile
from pathlib import Path
import fiona
from fiona.model import to_dict
from rasterio.warp import transform_geom
from ..core import catalog
from ..core.config import DATA


def extract_zip(source, destination, max_bytes=1_000_000_000):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        if len(archive.infolist()) > 5000 or sum(i.file_size for i in archive.infolist()) > max_bytes:
            raise ValueError('ZIP supera el límite de extracción')
        for item in archive.infolist():
            path = (destination / item.filename.replace('\\', '/')).resolve()
            if not path.is_relative_to(destination) or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError('ZIP contiene rutas no permitidas')
        archive.extractall(destination)
    return destination


def import_vector(source, identifier, title, attribution='', layer=None):
    catalog.validate_id(identifier)
    source = Path(source)
    if source.suffix.lower() == '.shp':
        siblings = {p.suffix.lower() for p in source.parent.iterdir() if p.stem.lower() == source.stem.lower()}
        if not {'.shp', '.shx', '.dbf', '.prj'} <= siblings:
            raise ValueError('Shapefile requiere .shp, .shx, .dbf y .prj juntos')
    features = []
    with fiona.open(source, layer=layer) as src:
        if not src.crs:
            raise ValueError('Capa sin CRS; definirlo correctamente antes de importarla')
        for feature in src:
            obj = to_dict(feature)
            if not obj['geometry']:
                continue
            obj['geometry'] = transform_geom(src.crs, 'EPSG:4326', obj['geometry'], precision=7)
            features.append(obj)
    if not features:
        raise ValueError('Capa vectorial vacía')
    target = DATA / 'vectors' / f'{identifier}_{uuid.uuid4().hex[:12]}.geojson'
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix('.tmp')
    temp.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}, ensure_ascii=False), encoding='utf-8')
    os.replace(temp, target)
    catalog.publish_vector(identifier, title, target, attribution)
    return target


def boundary_geometries(path, target_crs):
    with fiona.open(path) as src:
        if not src.crs:
            raise ValueError('Límite sin CRS')
        geometries = [transform_geom(src.crs, target_crs, to_dict(f['geometry']))
                      for f in src if f['geometry'] and f['geometry']['type'] in ('Polygon', 'MultiPolygon')]
    if not geometries:
        raise ValueError('El límite debe contener polígonos')
    return geometries
