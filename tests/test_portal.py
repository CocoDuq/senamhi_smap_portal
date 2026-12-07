"""Pruebas de comportamiento científico y del contrato HTTP, sin credenciales."""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

SANDBOX = tempfile.TemporaryDirectory(prefix='smap_portal_tests_')
os.environ['DATA_DIR'] = SANDBOX.name

import h5py
import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_origin
from backend.core import catalog
from backend.core.config import DATA, ROOT
from backend.processing.daily import day_window, overlap_hours, weighted_daily
from backend.processing.rasters import publish_array, import_raster
from backend.processing.vectors import import_vector, extract_zip
from backend.services.point import query_point
from backend.ingest.smap import GLOBAL_TRANSFORM, GRID_SHAPE, PERU_BBOX, process_day, selected_files
from backend import server
from http.server import ThreadingHTTPServer
from scripts import build_preview


class PreviewBuildTests(unittest.TestCase):
    def test_uses_sixty_hour_cutoff_and_keeps_searching_after_a_gap(self):
        existing = json.dumps({'layers': [{'id': 'smap_l4_surface', 'dates': ['2026-12-04']}]})
        expected_days = ['2026-12-05', '2026-12-03', '2026-12-02', '2026-12-01',
                         '2026-11-30', '2026-11-29', '2026-11-28']
        with (
            patch.object(build_preview, 'datetime') as clock,
            patch.object(build_preview, 'manage'),
            patch.object(build_preview.subprocess, 'check_output', return_value=existing),
            patch.object(build_preview, 'publish_day', side_effect=[False, True, True, True, True, True, True]) as publish,
        ):
            clock.now.return_value = datetime(2026, 12, 7, 13)
            build_preview.main()
        self.assertEqual([call.args[0].isoformat() for call in publish.call_args_list], expected_days)


class PortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog.init()
        cls.boundary = import_vector(ROOT/'data/vectors/peru.geojson', 'peru', 'Perú de referencia')
        cls.transform = from_origin(-74, -3, 0.1, 0.1)
        cls.values = np.full((10, 10), 0.25, dtype='float32')
        cls.values[0, 0] = np.nan
        cls.path = publish_array(cls.values, cls.transform, 'EPSG:4326', 'unit_surface', '2026-11-20',
                                 {'title': 'Fixture', 'units': 'm3/m3', 'is_demo': True})
        server.MODULES = server.load_modules()
        server.EXTRA_ROUTES = {key: value for m in server.MODULES for key, value in m.ROUTES.items()}
        cls.http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.http.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def get(self, suffix):
        return urllib.request.urlopen(self.base+suffix)

    def test_recent_views_use_published_dates_and_compare_only_adjacent_days(self):
        layer = 'recent_test'
        meta = {'title': 'Fixture reciente', 'units': 'm3/m3', 'is_demo': True}
        dates_and_values = [
            ('2026-07-31', 0.05), ('2026-08-01', 0.06), ('2026-08-05', 0.07),
            ('2026-09-01', 0.08), ('2026-11-01', 0.1), ('2026-11-15', 0.2),
            ('2026-11-19', 0.25), ('2026-11-20', 0.3),
        ]
        for day, value in dates_and_values:
            values = np.full((10, 10), value, dtype='float32')
            values[0, 0] = np.nan
            publish_array(values, self.transform, 'EPSG:4326', layer, day, meta)
        with self.get('/api/catalog') as response:
            recent = next(item['recent'] for item in json.load(response)['layers'] if item['id'] == layer)
        self.assertEqual((recent['start'], recent['end']), ('2026-08-01', '2026-11-20'))
        self.assertEqual(list(recent['metadata']), [day for day, _ in dates_and_values[1:]])
        location = 'lat=-3.15&lon=-73.85'
        with self.get(f'/api/history/point?layer={layer}&start={recent["start"]}&end={recent["end"]}&available=1&{location}') as response:
            series = json.load(response)
        self.assertEqual([row['date'] for row in series], list(recent['metadata']))
        self.assertEqual([row['value'] for row in series], [value for _, value in dates_and_values[1:]])
        with self.get(f'/api/anomaly?layer={layer}&date=2026-11-20&{location}') as response:
            anomaly = json.load(response)
        self.assertEqual(anomaly['previous_date'], '2026-11-19')
        self.assertAlmostEqual(anomaly['value'], 0.05)
        with self.get(f'/api/anomaly?layer={layer}&date=2026-11-20&lat=-3.05&lon=-73.95') as response:
            self.assertIsNone(json.load(response)['value'])
        with self.assertRaises(urllib.error.HTTPError) as missing:
            self.get(f'/api/anomaly?layer={layer}&date=2026-11-19&{location}')
        self.assertEqual(missing.exception.code, 404)
        with self.get(f'/tiles/{layer}/2026-11-20/7/37/65.png?mode=anomaly') as response:
            image = Image.open(BytesIO(response.read())).convert('RGBA')
        self.assertGreater(image.getchannel('A').getextrema()[1], 0)
        self.assertEqual(image.getchannel('A').getextrema()[0], 0)

    def test_day_lima_window_and_nine_weights(self):
        start, end = day_window('2026-11-20')
        self.assertEqual(start.hour, 5)
        self.assertEqual(end.hour, 5)
        centers = [start-timedelta(minutes=30)+timedelta(hours=3*i) for i in range(9)]
        weights = [overlap_hours(c, start, end) for c in centers]
        self.assertEqual(weights, [1]+[3]*7+[2])
        mean, hours, _ = weighted_daily([(c, np.array([[i/10]])) for i, c in enumerate(centers)], start, end)
        self.assertAlmostEqual(float(mean[0, 0]), sum(i/10*w for i, w in enumerate(weights))/24, places=6)
        self.assertEqual(float(hours[0, 0]), 24)

    def test_missing_hours_remain_nodata(self):
        start, end = day_window('2026-11-20')
        center = start-timedelta(minutes=30)
        mean, _, _ = weighted_daily([(center, np.array([[0.5]]))], start, end)
        self.assertTrue(np.isnan(mean[0, 0]))

    def test_utc_day_uses_eight_equal_intervals(self):
        start, end = day_window('2026-11-20', 'UTC')
        centers = [start+timedelta(minutes=90, hours=3*i) for i in range(8)]
        self.assertEqual([overlap_hours(c, start, end) for c in centers], [3]*8)

    def test_reject_duplicate_interval(self):
        start, end = day_window('2026-11-20')
        center = start-timedelta(minutes=30)
        with self.assertRaises(ValueError):
            weighted_daily([(center, np.array([[0.5]]))]*2, start, end)

    def test_point_is_source_pixel_and_nodata_is_null(self):
        result = query_point('unit_surface', '2026-11-20', -3.15, -73.85)
        self.assertEqual(result['value'], 0.25)
        self.assertEqual(result['status'], 'ok')
        self.assertIsNone(query_point('unit_surface', '2026-11-20', -3.05, -73.95)['value'])
        self.assertIsNone(query_point('unit_surface', '2026-11-20', 0, 0)['value'])

    def test_cog_and_metadata(self):
        with rasterio.open(self.path) as src:
            self.assertEqual(src.tags(ns='IMAGE_STRUCTURE').get('LAYOUT'), 'COG')
            self.assertEqual(src.tags()['UNITS'], 'm3/m3')
            self.assertAlmostEqual(src.transform.a, 0.1)

    def test_percent_import_and_physical_range(self):
        source = DATA/'percent.tif'
        with rasterio.open(source, 'w', driver='GTiff', width=10, height=10, count=1,
                           dtype='float32', crs='EPSG:4326', transform=self.transform, nodata=-9999) as dst:
            dst.write(np.full((10, 10), 25, dtype='float32'), 1)
        import_raster(source, 'percent_surface', '2026-11-20', 'Porcentaje', self.boundary, units='percent')
        self.assertEqual(query_point('percent_surface', '2026-11-20', -3.15, -73.85)['value'], 0.25)
        with self.assertRaises(ValueError):
            import_raster(source, 'bad_surface', '2026-11-20', 'Incorrecto', self.boundary)

    def test_api_and_module(self):
        with self.get('/api/point?layer=unit_surface&date=2026-11-20&lat=-3.15&lon=-73.85') as r:
            self.assertEqual(json.load(r)['value'], 0.25)
        with self.get('/api/modules/raster_summary?layer=unit_surface&date=2026-11-20') as r:
            self.assertEqual(json.load(r)['count'], 99)
        with self.get('/api/vectors/peru') as r:
            self.assertEqual(json.load(r)['type'], 'FeatureCollection')

    def test_api_invalid_missing_and_private_paths(self):
        for path, code in [('/api/point?layer=unit_surface&date=2026-11-20&lat=nan&lon=0', 400),
                           ('/api/point?layer=unit_surface&date=2020-01-01&lat=0&lon=0', 404),
                           ('/../.env', 404), ('/%2e%2e/.env', 404), ('/data/catalog.sqlite', 404)]:
            with self.assertRaises(urllib.error.HTTPError) as context:
                self.get(path)
            self.assertEqual(context.exception.code, code)

    def test_tiles_valid_png_and_cache_revision(self):
        url = '/tiles/unit_surface/2026-11-20/0/0/0.png?palette=suelo&min=0&max=0.6'
        with self.get(url) as r:
            png = Image.open(BytesIO(r.read()))
            self.assertEqual(png.size, (256, 256))
            self.assertEqual(png.mode, 'RGBA')
            first = r.headers['ETag']
        publish_array(self.values+0.1, self.transform, 'EPSG:4326', 'unit_surface', '2026-11-20',
                      {'title': 'Fixture', 'units': 'm3/m3', 'is_demo': True})
        with self.get(url) as r:
            self.assertNotEqual(first, r.headers['ETag'])
        # Restituye la ficha compartida entre pruebas.
        catalog.publish('unit_surface', '2026-11-20', self.path,
                        {'title': 'Fixture', 'units': 'm3/m3', 'is_demo': True})

    def test_tile_style_validation(self):
        for query in ('palette=bad', 'min=nan', 'min=0.6&max=0.1', 'min=-0.1&max=0.8', 'min=0&max=1.1'):
            with self.assertRaises(urllib.error.HTTPError) as context:
                self.get('/tiles/unit_surface/2026-11-20/0/0/0.png?'+query)
            self.assertEqual(context.exception.code, 400)

    def test_athena_public_configuration(self):
        with self.get('/api/config') as response:
            config = json.load(response)
        self.assertEqual(config['products']['smap_l4_surface']['label'], 'SMAP L4 Global - Surface Soil Moisture')
        self.assertEqual(config['products']['smap_l4_surface']['default_range'], [0, 1])
        self.assertTrue({'cividis', 'magma', 'mako', 'turbo', 'viridis'}.issubset(config['palettes']))
        self.assertNotIn('EARTHDATA_PASSWORD', config)
        self.assertIn('blank', {item['id'] for item in config['basemaps']})

    def test_athena_pages_and_brand_assets(self):
        for suffix, expected in [('/', b'ATHENA'), ('/about.html', b'Ingresar al visor'),
                                 ('/assets/logo-senamhi.svg', b'<svg')]:
            with self.get(suffix) as response:
                self.assertIn(expected, response.read())

    def test_zip_traversal_rejected(self):
        path = DATA/'bad.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('../escape.txt', 'bad')
        with self.assertRaises(ValueError):
            extract_zip(path, DATA/'extract')

    def test_hdf5_daily_pipeline_on_sparse_global_fixtures(self):
        from pyproj import Transformer
        from rasterio.warp import transform_bounds
        from rasterio.windows import from_bounds
        west, south, east, north = transform_bounds(4326, 6933, *PERU_BBOX)
        window = from_bounds(west, south, east, north, GLOBAL_TRANSFORM)
        row, col = int(np.floor(window.row_off)), int(np.floor(window.col_off))
        x, y = GLOBAL_TRANSFORM*(col+0.5, row+0.5)
        lon, lat = Transformer.from_crs(6933, 4326, always_xy=True).transform(x, y)
        start, end = day_window('2026-11-20')
        folder = DATA/'raw'/'fixtures'
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(9):
            center = start-timedelta(minutes=30)+timedelta(hours=3*i)
            path = folder/f'SMAP_L4_SM_gph_{center:%Y%m%dT%H%M%S}_Vv8010_001.h5'
            with h5py.File(path, 'w') as file:
                field = file.create_dataset('Geophysical_Data/sm_surface', GRID_SHAPE,
                                            dtype='f4', chunks=(32, 32), fillvalue=0.2)
                field.attrs['_FillValue'] = -9999.0
                file.create_dataset('cell_lat', GRID_SHAPE, dtype='f4', chunks=(32, 32), fillvalue=lat)
                file.create_dataset('cell_lon', GRID_SHAPE, dtype='f4', chunks=(32, 32), fillvalue=lon)
        self.assertEqual(len(selected_files(folder, start, end)), 9)
        process_day('2026-11-20', folder, self.boundary)
        result = query_point('smap_l4_surface', '2026-11-20', -3.75, -73.25)
        self.assertEqual(result['value'], 0.2)
        _, meta = catalog.raster('smap_l4_surface', '2026-11-20')
        self.assertEqual(meta['minimum_valid_hours'], 24)


if __name__ == '__main__':
    unittest.main()
