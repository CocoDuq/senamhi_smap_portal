"""HTTP nativo de Python: misma procedencia para HTML, API y teselas."""
import gzip
import hashlib
import json
import logging
import math
import mimetypes
import re
import threading
from datetime import date, timedelta
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
import fiona
from .core import catalog
from .core.config import FRONTEND, HOST, PORT, TIMEZONE, ROOT, data_path
from .core.palettes import PALETTES
from .services.point import query_point, sample_point, validate_point
from .services.history import BOUNDARY_FILES, point_history, zone_history
from .services import temporal
from .services.tiles import render as render_tile, render_anomaly
from .modules.registry import load_modules

LOG = logging.getLogger('portal')
TILE_SEMAPHORE = threading.BoundedSemaphore(4)
MODULES = []
EXTRA_ROUTES = {}


def anomaly_sources(layer, day):
    previous_day = (date.fromisoformat(catalog.validate_date(day)) - timedelta(days=1)).isoformat()
    current, meta = catalog.raster(layer, day)
    previous, previous_meta = catalog.raster(layer, previous_day)
    if meta['units'] != previous_meta['units']:
        raise ValueError('Las unidades de ambos días deben coincidir')
    return current, previous, meta, previous_day


@lru_cache(maxsize=256)
def cached_tile(path, stamp, z, x, y, palette, vmin, vmax):
    # stamp invalida la caché si se reemplaza un archivo fuera del publicador.
    return render_tile(path, stamp, z, x, y, palette, vmin, vmax)


@lru_cache(maxsize=1)
def basin_index(path, revision):
    basins = []
    with fiona.open(path) as source:
        for feature in source:
            name = (feature.properties.get('Nombre') or '').strip()
            if name and feature.geometry:
                west, south, east, north = fiona.bounds(feature)
                basins.append({'name': name, 'bounds': [[south, west], [north, east]]})
    return basins


@lru_cache(maxsize=2)
def compressed_vector(path, revision):
    return gzip.compress(path.read_bytes(), compresslevel=3, mtime=0)


class Handler(BaseHTTPRequestHandler):
    server_version = 'SoilMoisturePortal/1.0'

    def respond(self, body, mime, status=200, cache='no-store', etag=None, encoding=None):
        if etag and self.headers.get('If-None-Match') == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.end_headers()
            return
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        if encoding:
            self.send_header('Content-Encoding', encoding)
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        if etag:
            self.send_header('ETag', etag)
        self.end_headers()
        self.wfile.write(body)

    def json(self, value, status=200):
        self.respond(json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8'),
                     'application/json; charset=utf-8', status)

    def do_GET(self):
        try:
            self.route()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except FileNotFoundError as exc:
            self.json({'error': str(exc) if str(exc).startswith(('No hay', 'Capa ')) else 'Recurso no encontrado'}, 404)
        except (ValueError, KeyError, OverflowError) as exc:
            self.json({'error': 'Parámetros inválidos: ' + str(exc)}, 400)
        except Exception:
            LOG.exception('Error atendiendo una solicitud')
            self.json({'error': 'Error interno. Consultar el registro del servidor.'}, 500)

    def do_POST(self):
        try:
            path = urlsplit(self.path).path
            if path not in ('/api/temporal/jobs', '/api/temporal/clear'):
                return self.json({'error': 'Recurso no encontrado'}, 404)
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096 or self.headers.get_content_type() != 'application/json':
                raise ValueError('Se requiere una solicitud JSON')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError('Se requiere un objeto JSON')
            if path.endswith('/clear'):
                temporal.clear_period(body['scope'])
                return self.json({'status': 'ok'})
            publish = body['publish']
            if not isinstance(publish, bool):
                raise ValueError('Modo de análisis inválido')
            job = temporal.submit(body['scope'], body['layer'], body['start'], body['end'],
                                  float(body['lat']), float(body['lon']), publish, body.get('request_id'))
            return self.json({'job': job}, 202)
        except temporal.Busy as exc:
            self.json({'error': str(exc)}, 409)
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            self.json({'error': str(exc)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            LOG.exception('Error iniciando análisis temporal')
            self.json({'error': 'No se pudo iniciar el análisis.'}, 500)

    def route(self):
        import os
        url = urlsplit(self.path)
        path = unquote(url.path)
        params = {k: v[-1] for k, v in parse_qs(url.query).items()}
        scope = params.get('scope')
        if path == '/api/health':
            return self.json({'status': 'ok'})
        if path == '/api/config':
            basemaps = json.loads((ROOT/'config/basemaps.json').read_text(encoding='utf-8'))
            base_url = os.getenv('BASEMAP_URL', 'auto').strip()
            default_base = 'streets'
            if not base_url:
                basemaps = [item for item in basemaps if item['id'] == 'blank']
                default_base = 'blank'
            elif base_url != 'auto':
                basemaps.insert(0, {'id': 'custom', 'name': 'Mapa base configurado', 'url': base_url,
                                    'attribution': os.getenv('BASEMAP_ATTRIBUTION', ''), 'max_zoom': 19})
                default_base = 'custom'
            return self.json({'timezone': TIMEZONE, 'palettes': PALETTES,
                              'products': json.loads((ROOT/'config/products.json').read_text(encoding='utf-8')),
                              'basemaps': basemaps, 'default_basemap': default_base})
        if path == '/api/catalog':
            vectors = catalog.vectors()
            for vector in vectors:
                file = catalog.vector_path(vector['id'])
                vector['revision'] = str(file.stat().st_mtime_ns)
            return self.json({'layers': temporal.visible_layers(scope), 'vectors': vectors})
        if path.startswith('/api/temporal/jobs/'):
            return self.json(temporal.job_status(scope, path.removeprefix('/api/temporal/jobs/')))
        if path == '/api/anomaly':
            lat, lon = float(params['lat']), float(params['lon'])
            validate_point(lat, lon)
            current, previous, meta, previous_day = anomaly_sources(params['layer'], params['date'])
            sample, baseline = sample_point(current, lat, lon), sample_point(previous, lat, lon)
            value = round(sample[0] - baseline[0], 6) if sample and baseline else None
            return self.json({'value': value, 'units': meta['units'], 'previous_date': previous_day,
                              'anomaly': True, 'status': 'ok' if value is not None else 'no_data'})
        if path == '/api/point':
            loaded = {} if params.get('published') == '1' else temporal.loaded_records(scope, params['layer'])
            return self.json(query_point(params['layer'], params['date'], float(params['lat']), float(params['lon']),
                                         percentiles=params.get('mode') == 'percentiles',
                                         record=loaded.get(params['date'])))
        if path == '/api/history/point':
            return self.json(point_history(params['layer'], float(params['lat']), float(params['lon']),
                                           params['start'], params['end'], available=params.get('available') == '1'))
        if path == '/api/history/zone':
            loaded = None if params.get('published') == '1' else temporal.loaded_records(scope, params['layer'])
            return self.json(zone_history(params['layer'], params['kind'], int(params['index']),
                                          params['start'], params['end'], loaded, available=params.get('available') == '1'))
        if path == '/api/basins':
            file = data_path('vectors/cuencas.geojson')
            return self.json(basin_index(file, file.stat().st_mtime_ns))
        if path in ('/api/basins/map', '/api/departments/map'):
            filename = BOUNDARY_FILES['basin' if path == '/api/basins/map' else 'department']
            file = data_path(f'vectors/{filename}')
            revision = file.stat().st_mtime_ns
            return self.respond(compressed_vector(file, revision), 'application/geo+json; charset=utf-8',
                                cache='public, max-age=0, must-revalidate',
                                etag=f'"{filename}-{revision}"', encoding='gzip')
        if path == '/api/modules':
            return self.json([m.INFO for m in MODULES])
        if path in EXTRA_ROUTES:
            return self.json(EXTRA_ROUTES[path](params))
        if path.startswith('/api/vectors/'):
            file = catalog.vector_path(path.removeprefix('/api/vectors/'))
            return self.respond(file.read_bytes(), 'application/geo+json; charset=utf-8')
        match = re.fullmatch(r'/tiles/([a-z][a-z0-9_]{0,63})/(\d{4}-\d{2}-\d{2})/(\d+)/(\d+)/(\d+)\.png', path)
        if match:
            layer, day, z, x, y = match.groups()
            z, x, y = int(z), int(x), int(y)
            if not (0 <= z <= 18 and 0 <= x < 2**z and 0 <= y < 2**z):
                raise ValueError('Tesela fuera de rango')
            if params.get('mode') == 'anomaly':
                current, previous, _, _ = anomaly_sources(layer, day)
                revisions = (str(current), current.stat().st_mtime_ns,
                             str(previous), previous.stat().st_mtime_ns, z, x, y)
                etag = '"' + hashlib.sha256(repr(revisions).encode()).hexdigest()[:24] + '"'
                return self.respond(render_anomaly(*revisions), 'image/png',
                                    cache='public, max-age=0, must-revalidate', etag=etag)
            loaded = {} if params.get('published') == '1' else temporal.loaded_records(scope, layer)
            file, meta = loaded.get(day) or catalog.raster(layer, day)
            palette = params.get('palette', meta.get('palette', 'suelo'))
            default = meta.get('default_range', [0, 1])
            vmin, vmax = float(params.get('min', default[0])), float(params.get('max', default[1]))
            if palette not in PALETTES or not all(map(math.isfinite, (vmin, vmax))) or not 0 <= vmin < vmax <= 1:
                raise ValueError('Escala inválida; se requiere 0 ≤ mínimo < máximo ≤ 1')
            signature = f'{meta.get("revision")}|{file.stat().st_mtime_ns}|{z}|{x}|{y}|{palette}|{vmin}|{vmax}'
            etag = '"' + hashlib.sha256(signature.encode()).hexdigest()[:24] + '"'
            with TILE_SEMAPHORE:
                body = cached_tile(str(file), file.stat().st_mtime_ns, z, x, y, palette, vmin, vmax)
            return self.respond(body, 'image/png', cache='public, max-age=0, must-revalidate', etag=etag)
        if path.startswith(('/api/', '/tiles/')):
            raise FileNotFoundError()
        relative = 'index.html' if path == '/' else path.lstrip('/')
        file = (FRONTEND / relative).resolve()
        if not file.is_relative_to(FRONTEND.resolve()) or not file.is_file():
            raise FileNotFoundError()
        mime = mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
        if mime.startswith('text/') or file.suffix == '.js':
            mime += '; charset=utf-8'
        self.respond(file.read_bytes(), mime, cache='no-cache')


def main():
    global MODULES, EXTRA_ROUTES
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    catalog.init()
    MODULES = load_modules()
    for module in MODULES:
        for route, function in module.ROUTES.items():
            if not route.startswith('/api/modules/') or route in EXTRA_ROUTES:
                raise ValueError('Ruta de módulo inválida o duplicada')
            EXTRA_ROUTES[route] = function
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    LOG.info('Visor disponible en http://%s:%s', HOST, server.server_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
