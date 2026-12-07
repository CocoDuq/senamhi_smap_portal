import {request} from './api.js';
import {createMap} from './map.js';
import {element, options, drawLegend, automaticMaximum, status, bindUnitInterval, styleIsValid} from './controls.js';
import {initTheme} from './theme.js';
import {drawHistory} from './history-chart.js';

let config, view, layers = [], current, activePointRequest;
let selection;
let rangeKey;
let style = {palette: 'humedad_continua', min: 0, max: 1, opacity: 0.85};
const knownVectors = new Map();
const day = () => element('date').value;
const dateLabel = value => new Intl.DateTimeFormat('es-PE', {day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'}).format(new Date(value + 'T12:00:00Z'));
const displayedMetadata = () => current.recent.metadata;
const displayedDates = () => Object.keys(displayedMetadata()).sort();
const product = item => config.products?.[item.id] || {};
const productLabel = item => product(item).label || item.title;
const boundarySearches = [
  {id: 'department', path: '/api/departments/map', title: 'Límites departamentales',
    prompt: 'Selecciona un departamento', plural: 'departamentos'},
  {id: 'basin', path: '/api/basins/map', title: 'Límites hidrográficos',
    prompt: 'Selecciona una unidad hidrográfica', plural: 'unidades hidrográficas'},
];
const zoneSeries = [
  {key: 'min', label: 'Mínimo'}, {key: 'max', label: 'Máximo'},
  {key: 'mean', label: 'Promedio'}, {key: 'median', label: 'Mediana'},
];

async function inspect(lat, lon, center = false, zone) {
  if (!current || !day()) return status('Selecciona un producto y una fecha.', true);
  selection = {lat, lon, zone};
  activePointRequest?.abort();
  view.closePopup();
  if (center) view.locate(lat, lon);
  activePointRequest = new AbortController();
  return showRecentSeries(lat, lon, zone, activePointRequest);
}

async function showRecentSeries(lat, lon, zone, controller) {
  const {signal} = controller;
  const {start, end} = current.recent;
  const params = new URLSearchParams({layer: current.id, start, end, available: '1'});
  const name = zone ? element(zone.id).selectedOptions[0].textContent : 'Serie de humedad del suelo';
  const {popup, chart} = view.openHistoryPopup({lat, lng: lon}, name,
    [productLabel(current), `${dateLabel(start)} – ${dateLabel(end)}`]);
  popup.once('remove', () => controller.abort());
  const path = zone ? '/api/history/zone' : '/api/history/point';
  if (zone) {
    params.set('kind', zone.id);
    params.set('index', zone.index);
    params.set('published', '1');
  } else {
    params.set('lat', lat);
    params.set('lon', lon);
  }
  status('');
  chart.textContent = 'Cargando serie…';
  try {
    const rows = await request(path + '?' + params, {signal});
    if (signal.aborted) return;
    drawHistory(chart, rows, zone ? zoneSeries : [{key: 'value', label: 'Humedad'}]);
  } catch {
    if (!signal.aborted) chart.textContent = 'No se pudo cargar la serie de los últimos siete días.';
  }
  if (!signal.aborted) popup.update();
}

function showDay() {
  activePointRequest?.abort();
  view.closePopup();
  if (!current || !day()) {
    rangeKey = undefined;
    view.clearRaster(); element('legend').hidden = true;
    element('source-detail').textContent = 'Sin fecha disponible';
    return;
  }
  const meta = displayedMetadata()[day()], detail = product(current);
  const key = `${current.id}|${day()}|${meta.revision}`;
  if (rangeKey !== key) {
    rangeKey = key;
    style = {...style, min: 0, max: automaticMaximum(meta.max)};
    element('minimum').value = style.min.toFixed(1);
    element('maximum').value = style.max.toFixed(1);
    for (const id of ['minimum', 'maximum']) element(id).dispatchEvent(new Event('athena:range-reset'));
    styleIsValid();
  }
  const rasterStyle = style.palette === 'percentiles' ? {...style, min: 0, max: 1} : style;
  view.setRaster(current.id, day(), rasterStyle, meta.revision, {published: true});
  drawLegend(config, style);
  element('source-title').textContent = detail.info_title || meta.title;
  element('source-description').textContent = detail.info_description || `Humedad del suelo · ${meta.depth || 'profundidad según producto'}.`;
  element('source-detail').textContent = dateLabel(day());
  element('sample-note').hidden = !meta.is_demo;
  const dates = displayedDates(), index = dates.indexOf(day());
  const dayInfo = meta.timezone === 'America/Lima' ? 'Día calendario de Perú · UTC−5.' : `Día: ${meta.timezone || 'según producto'}.`;
  element('date-info').textContent = dates.length < 7 ? `${dayInfo} Fechas publicadas: ${dates.length} de 7.` : dayInfo;
  element('previous').disabled = index <= 0;
  element('next').disabled = index >= dates.length - 1;
  status('');
  if (selection) inspect(selection.lat, selection.lon, false, selection.zone);
}

function chooseLayer(preferredDate) {
  current = layers.find(item => item.id === element('layer').value);
  if (!current) {
    element('date').replaceChildren(); element('date').disabled = true;
    element('previous').disabled = element('next').disabled = true;
    element('product-description').textContent = 'No hay productos publicados.';
    element('product-adjustment').textContent = '';
    showDay(); return status('Importa un ráster o ejecuta la demostración para comenzar.', true);
  }
  const detail = product(current);
  element('product-description').textContent = detail.description || current.description || 'Descripción del producto pendiente de definir.';
  element('product-adjustment').textContent = detail.adjustment || '';
  const dates = displayedDates();
  const selected = dates.includes(preferredDate) ? preferredDate : current.recent.end;
  options(element('date'), dates.map(value => ({value, label: dateLabel(value)})), selected);
  showDay();
}

async function loadCatalog() {
  const selectedLayer = current?.id, selectedDate = day();
  const wasLatest = selectedDate === (current?.recent.end);
  element('refresh').disabled = true; element('refresh').setAttribute('aria-busy', 'true');
  try {
    const [catalog, updatedConfig] = await Promise.all([request('/api/catalog'), request('/api/config')]);
    config = updatedConfig; layers = catalog.layers.filter(item => item.id !== 'smap_l4_rootzone');
    const preferred = layers.find(item => item.id === selectedLayer)?.id || layers.find(item => !item.is_demo)?.id || layers[0]?.id;
    options(element('layer'), layers.map(item => ({value: item.id, label: productLabel(item)})), preferred);
    const sameLayer = preferred === selectedLayer;
    chooseLayer(sameLayer && !wasLatest ? selectedDate : undefined);
    const validIds = new Set(catalog.vectors.map(item => item.id));
    view.removeMissingVectors(validIds);
    for (const id of knownVectors.keys()) if (!validIds.has(id)) knownVectors.delete(id);
    await Promise.all(catalog.vectors.map(async meta => {
      const revision = `${meta.revision}|${meta.title}|${meta.attribution}`;
      if (knownVectors.get(meta.id) === revision) return;
      try {
        const geojson = await request('/api/vectors/' + encodeURIComponent(meta.id));
        view.setVector(meta, geojson); knownVectors.set(meta.id, revision);
      } catch (error) { status('No se pudo cargar una capa de referencia: ' + error.message, true); }
    }));
  } finally {
    element('refresh').disabled = false; element('refresh').setAttribute('aria-busy', 'false');
  }
}

async function loadBoundarySearch({id, path, title, prompt, plural}) {
  const select = element(id);
  try {
    const units = view.setBoundaries(id, title, await request(path, {cache: 'default'}));
    units.sort((a, b) => a.name.localeCompare(b.name, 'es-PE', {numeric: true}));
    const totals = new Map();
    const occurrences = new Map();
    for (const {name} of units) totals.set(name, (totals.get(name) || 0) + 1);
    const items = units.map(({name, index}) => {
      const number = (occurrences.get(name) || 0) + 1;
      occurrences.set(name, number);
      return {value: String(index), label: totals.get(name) > 1 ? `${name} (${number})` : name};
    });
    options(select, [{value: '', label: prompt}, ...items], '');
    select.disabled = !items.length;
    if (!items.length) element(`${id}-status`).textContent = `No hay ${plural} para mostrar.`;
    select.addEventListener('change', () => {
      resetPointSearch();
      if (!select.value) {
        view.clearBoundary();
        return;
      }
      const index = Number(select.value);
      const latlng = view.selectBoundary(id, index, true);
      inspect(latlng.lat, latlng.lng, false, {id, index});
    });
  } catch {
    options(select, [], '');
    element(`${id}-status`).textContent = `No se pudieron cargar los datos de ${plural}.`;
  }
}

function resetPointSearch() {
  selection = undefined;
  activePointRequest?.abort();
  view.clearPoint();
  status('');
}

async function start() {
  initTheme();
  config = await request('/api/config'); view = createMap(config);
  for (const id of ['minimum', 'maximum']) bindUnitInterval(element(id));
  for (const radio of document.querySelectorAll('[name="appearance-mode"]')) {
    radio.addEventListener('change', () => {
      if (!radio.checked) return;
      style = {...style, palette: radio.value};
      const percentiles = radio.value === 'percentiles';
      element('volumetric-options').disabled = percentiles;
      element('percentile-note').hidden = !percentiles;
      styleIsValid();
      showDay();
    });
  }
  new ResizeObserver(([entry]) => {
    document.documentElement.style.setProperty('--header-height', `${entry.target.getBoundingClientRect().height}px`);
  }).observe(document.querySelector('.topbar'));
  element('layer').addEventListener('change', () => chooseLayer());
  element('date').addEventListener('change', () => showDay());
  for (const [id, step] of [['previous', -1], ['next', 1]]) element(id).addEventListener('click', () => {
    if (!current) return;
    const dates = displayedDates();
    const index = dates.indexOf(day()) + step;
    if (index >= 0 && index < dates.length) {
      element('date').value = dates[index]; showDay();
    }
  });
  element('style-form').addEventListener('submit', event => {
    event.preventDefault();
    if (!styleIsValid()) return;
    style.opacity = Number(element('opacity').value) / 100;
    if (element('volumetric-options').disabled) {
      view.setOpacity(style.opacity);
      return;
    }
    style.min = Number(element('minimum').value);
    style.max = Number(element('maximum').value);
    for (const [id, value] of [['minimum', style.min], ['maximum', style.max]]) {
      element(id).value = value.toFixed(1);
      element(id).dispatchEvent(new Event('athena:range-reset'));
    }
    showDay();
  });
  element('opacity').addEventListener('input', event => {
    element('opacity-value').textContent = `${event.target.value} %`;
  });
  element('coordinates-form').addEventListener('submit', event => {
    event.preventDefault();
    const lat = Number(element('latitude').value), lon = Number(element('longitude').value);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return status('Coordenadas fuera de rango.', true);
    inspect(lat, lon, true);
  });
  element('national-view').disabled = false;
  element('national-view').addEventListener('click', () => {
    for (const {id} of boundarySearches) element(id).value = '';
    view.clearBoundary();
    resetPointSearch();
    view.fit();
  });
  view.map.on('overlayremove', ({name}) => {
    const search = boundarySearches.find(item => item.title === name);
    if (!search) return;
    element(search.id).value = '';
    if (selection?.zone?.id === search.id) resetPointSearch();
  });
  view.map.on('boundaryselect', event => {
    const {id, index, latlng} = event;
    element(id).value = String(index);
    view.selectBoundary(id, index, false);
    inspect(latlng.lat, latlng.lng, false, event);
  });
  view.map.on('click', ({latlng}) => {
    inspect(latlng.lat, latlng.lng);
  });
  element('refresh').addEventListener('click', () => loadCatalog().catch(error => status(error.message, true)));
  document.addEventListener('raster-error', () => status('No se pudo dibujar el ráster. Revisa la conexión y el registro de Python.', true));
  document.addEventListener('basemap-error', () => status('El mapa base no respondió. Puedes elegir otro en Capas y mapas base, debajo del zoom.', true));
  await loadCatalog();
  await Promise.all(boundarySearches.map(loadBoundarySearch));
  await view.waitForVisibleTiles();
}

async function initialize() {
  let deadline;
  const timeout = new Promise((_, reject) => {
    deadline = setTimeout(() => reject(new Error('la carga inicial está tardando más de lo previsto.')), 45000);
  });
  const minimum = new Promise(resolve => setTimeout(resolve, 720));
  try {
    await Promise.race([Promise.all([start(), minimum]), timeout]);
  } catch (error) {
    status('No se pudo completar la carga de ATHENA: ' + error.message, true);
    await minimum;
  } finally {
    clearTimeout(deadline);
    element('startup-loader').hidden = true;
    document.querySelector('.workspace').setAttribute('aria-busy', 'false');
  }
}
initialize();
