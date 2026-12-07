"""Verificación opcional de ATHENA en Chromium; usa exclusivamente datos temporales.

Instalación: pip install playwright; python -m playwright install chromium
Ejecución: python -m scripts.check_interface [--browser RUTA]
"""
import argparse
from contextlib import closing
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request


def main():
    from PIL import Image
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', help='Ejecutable Chromium existente; opcional')
    parser.add_argument('--screenshots-dir', type=Path, help='Guardar capturas de la revisión')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='athena_ui_') as temporary:
        data = Path(temporary)/'data'
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        env = {**os.environ, 'DATA_DIR': str(data), 'PORT': str(port), 'HOST': '127.0.0.1', 'BASEMAP_URL': 'auto'}
        def manage(*arguments):
            subprocess.run([sys.executable, 'manage.py', *map(str, arguments)], cwd=root, env=env,
                           check=True, stdout=subprocess.DEVNULL)
        manage('demo')
        boundary = {'type': 'FeatureCollection', 'features': [{
            'type': 'Feature', 'properties': {'Nombre': 'Polígono de prueba'},
            'geometry': {'type': 'Polygon', 'coordinates': [[
                [-73.4, -3.9], [-73.1, -3.9], [-73.1, -3.6], [-73.4, -3.6], [-73.4, -3.9],
            ]]},
        }]}
        for filename in ['limite_departamentos.geojson', 'cuencas.geojson']:
            (data/'vectors'/filename).write_text(json.dumps(boundary), encoding='utf-8')
        with closing(sqlite3.connect(data/'catalog.sqlite')) as db:
            sample = data/db.execute('SELECT path FROM rasters WHERE day=?', ('2026-11-25',)).fetchone()[0]
        with (Path(temporary)/'server.log').open('w') as log:
            process = subprocess.Popen([sys.executable, 'manage.py', 'serve'], cwd=root, env=env, stdout=log, stderr=log)
            base = f'http://127.0.0.1:{port}'
            try:
                for _ in range(100):
                    try:
                        urllib.request.urlopen(base+'/api/health', timeout=0.5).close()
                        break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError('El servidor de prueba no inició')
                with sync_playwright() as playwright:
                    launch = {'headless': True, 'args': ['--no-sandbox']}
                    if args.browser:
                        launch['executable_path'] = args.browser
                    browser = playwright.chromium.launch(**launch)
                    # El proveedor externo se sustituye por una tesela transparente:
                    # esta prueba valida las interacciones sin depender de su red.
                    stream = io.BytesIO()
                    Image.new('RGBA', (256, 256)).save(stream, format='PNG')
                    transparent = stream.getvalue()
                    errors, external_requests = [], []
                    def route_tiles(route):
                        external_requests.append(route.request.url)
                        route.fulfill(body=transparent, content_type='image/png')
                    def new_page(**options):
                        page = browser.new_page(**options)
                        page.set_default_timeout(10000)
                        page.route('https://**/*', route_tiles)
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        return page
                    def ready(page):
                        page.wait_for_function('document.querySelectorAll("#date option").length >= 6')
                        page.wait_for_selector('.leaflet-control-layers-overlays label', state='attached')
                    def capture(page, name):
                        if args.screenshots_dir:
                            args.screenshots_dir.mkdir(parents=True, exist_ok=True)
                            page.screenshot(path=str(args.screenshots_dir/(name+'.png')), full_page=True)
                    page = new_page(viewport={'width': 1440, 'height': 960}, color_scheme='light')
                    page.goto(base, wait_until='networkidle'); ready(page)
                    assert page.title().startswith('ATHENA')
                    assert page.locator('.sidebar > .panel > summary').all_text_contents() == [
                        'Fuente de información', 'Monitoreo diario', 'Localización']
                    assert page.locator('#data-view option').all_text_contents() == [
                        'Humedad de suelo superficial', 'Anomalía diaria']
                    page.locator('#startup-loader').wait_for(state='hidden')
                    page.locator('#map-appearance > summary').click()
                    assert page.locator('.institutional-logos img').evaluate_all('(a)=>a.every(i=>i.naturalWidth>0)')
                    auto_max = page.locator('#maximum').input_value()
                    assert page.locator('#legend-labels span').all_text_contents() == [
                        f'{i / 10:.1f}'.replace('.', ',') for i in range(round(float(auto_max) * 10) + 1)]
                    assert page.locator('#demo-banner, .map-heading, #vector-controls, .sidebar-footer').count() == 0
                    assert len(external_requests) > 0
                    capture(page, 'athena-light')
                    page.fill('#maximum', '2')
                    assert page.locator('#maximum').input_value() == auto_max
                    page.fill('#minimum', '-0.1')
                    assert page.locator('#minimum').input_value() == '0.0'
                    page.fill('#minimum', '0.8'); page.fill('#maximum', '0.4')
                    assert page.locator('#apply-style').is_disabled()
                    page.fill('#minimum', '0'); page.fill('#maximum', '1')
                    assert page.locator('#apply-style').is_enabled()
                    page.click('#apply-style')
                    before = page.locator('#legend-gradient').get_attribute('style')
                    page.click('[data-set-theme=dark]')
                    page.wait_for_function("document.querySelectorAll('.leaflet-tile[src*=\"tile.openstreetmap.org\"]').length > 0")
                    page.wait_for_timeout(180)
                    assert page.locator('#legend-gradient').get_attribute('style') == before
                    assert page.evaluate('localStorage.getItem("athena.theme")') == 'dark'
                    capture(page, 'athena-dark')
                    page.reload(wait_until='networkidle'); ready(page)
                    assert page.locator('html').get_attribute('data-theme') == 'dark'
                    page.locator('.leaflet-control-layers-toggle').click()
                    page.wait_for_selector('.leaflet-control-layers-expanded')
                    humidity = page.locator('.leaflet-control-layers-overlays label').filter(has_text='Humedad del suelo').locator('input')
                    humidity.uncheck()
                    assert page.locator('.leaflet-raster-pane .leaflet-tile').count() == 0
                    humidity.check()
                    page.mouse.move(500, 400)
                    page.fill('#latitude', '-3.75'); page.fill('#longitude', '-73.25')
                    page.click('#coordinates-form button')
                    page.locator('.popup-history svg').wait_for()
                    assert page.locator('.popup-history circle').count() == 6
                    page.locator('.leaflet-popup-close-button').click()
                    page.locator('#map').click()
                    page.locator('.popup-history svg').wait_for()
                    page.select_option('#date', '2026-11-24')
                    page.wait_for_selector('.leaflet-raster-pane .leaflet-tile[src*="/2026-11-24/"]')
                    page.select_option('#date', '2026-11-25')
                    page.click('#coordinates-form button')
                    page.select_option('#data-view', 'anomaly')
                    page.wait_for_function('document.querySelector(".leaflet-popup-content")?.textContent === "+0.015 m³/m³"')
                    assert page.locator('#date').is_enabled()
                    assert page.locator('#legend-title').inner_text() == 'Cambio de humedad'
                    page.select_option('#anomaly-statistic', 'median')
                    for polygon_type in ['department', 'basin']:
                        page.select_option('#' + polygon_type, '0')
                        page.get_by_text('· +0.015 m³/m³', exact=False).wait_for()
                        assert page.locator('.popup-history .history-legend li').all_text_contents() == [
                            'Mínimo', 'Máximo', 'Promedio', 'Mediana']
                    page.select_option('#date', '2026-11-20')
                    page.get_by_text('Anomalía de la mediana no disponible.', exact=False).wait_for()
                    page.select_option('#data-view', 'daily')
                    page.select_option('#date', '2026-11-25')
                    manage('import-raster', '--input', sample, '--layer', 'demo_surface', '--date', '2026-11-26', '--title', 'Ejemplo', '--demo', '--timezone', 'America/Lima')
                    page.click('#refresh')
                    page.wait_for_function('document.querySelector("#date").value === "2026-11-26"')
                    assert page.locator('#date option').count() == 7
                    manage('import-raster', '--input', sample, '--layer', 'smap_l4_surface', '--date', '2026-11-20', '--title', 'SMAP L4', '--demo', '--timezone', 'America/Lima')
                    vector_file = Path(temporary)/'hydro.geojson'
                    vector_file.write_text(json.dumps({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {},
                        'geometry': {'type': 'Polygon', 'coordinates': [[[-74,-4],[-73,-4],[-73,-3],[-74,-3],[-74,-4]]]}}]}))
                    manage('import-vector', '--input', vector_file, '--id', 'hydro_test', '--title', 'Límite hidrográfico de prueba')
                    page.click('#refresh'); page.wait_for_function('document.querySelectorAll("#layer option").length === 2')
                    page.select_option('#layer', 'smap_l4_surface')
                    assert page.locator('#date option').count() == 1
                    page.select_option('#data-view', 'anomaly')
                    assert 'Comparación no disponible' in page.locator('#data-view-info').inner_text()
                    assert page.locator('#legend').is_hidden()
                    page.select_option('#data-view', 'daily')
                    assert '0 y 5 cm' in page.locator('#product-description').inner_text()
                    if page.locator('.leaflet-control-layers-toggle').get_attribute('aria-expanded') != 'true':
                        page.locator('.leaflet-control-layers-toggle').click()
                    page.wait_for_selector('.leaflet-control-layers-expanded')
                    hydro = page.locator('.leaflet-control-layers-overlays label').filter(has_text='Límite hidrográfico de prueba').locator('input')
                    hydro.check(); assert hydro.is_checked()
                    page.mouse.move(500, 400)
                    page.click('.about-link'); page.wait_for_url('**/about.html')
                    assert page.locator('.about-hero h1').inner_text() == 'ATHENA v1.0'
                    assert page.locator('html').get_attribute('data-theme') == 'dark'
                    capture(page, 'athena-about')
                    page.click('.open-viewer'); ready(page)
                    for width, height in [(390, 844), (320, 740), (768, 1024)]:
                        mobile = new_page(viewport={'width': width, 'height': height}, is_mobile=True, has_touch=True)
                        mobile.goto(base, wait_until='networkidle'); ready(mobile)
                        assert not mobile.evaluate('document.documentElement.scrollWidth > innerWidth'), width
                        assert mobile.locator('.source-card').is_visible() and mobile.locator('#legend').is_visible()
                        if width == 390:
                            capture(mobile, 'athena-mobile')
                        mobile.close()
                    assert not errors, errors
                    browser.close()
                    print('OK: fechas, mapa, series de punto y polígono, anomalías, temas, catálogo y tres tamaños de pantalla.')
            finally:
                process.terminate(); process.wait(timeout=10)


if __name__ == '__main__':
    main()
