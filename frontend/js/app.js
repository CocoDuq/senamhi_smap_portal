import {request, post, pointURL} from './api.js';
import {createMap} from './map.js';
import {element, options, drawLegend, automaticMaximum, status, bindUnitInterval, styleIsValid} from './controls.js';
import {initTheme} from './theme.js';
import {drawHistory} from './history-chart.js';
import {temporalAnalysis} from './temporal.js';

let config, view, layers = [], current, activePointRequest;
let temporal;
let pointSequence = 0;
let zonePopup;
let rangeKey;
let style = {palette: 'humedad_continua', min: 0, max: 1, opacity: 0.85};
const knownVectors = new Map();
const day = () => element('date').value;
const dateLabel = value => new Intl.DateTimeFormat('es-PE', {day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'}).format(new Date(value + 'T12:00:00Z'));
const dataView = () => element('data-view').value;
const displayedMetadata = () => dataView() === 'period' ? current.metadata_by_date : current.recent.metadata;
const displayedDates = () => Object.keys(displayedMetadata()).sort();
const previousCalendarDay = value => new Date(Date.parse(value) - 86400000).toISOString().slice(0, 10);
function anomalyReference() {
  const previous = previousCalendarDay(current.recent.end);
  const metadata = current.recent.metadata;
  return metadata[previous] && metadata[previous].units === metadata[current.recent.end].units ? previous : null;
}

const product = item => config.products?.[item.id] || {};
const productLabel = item => product(item).label || item.title;
const boundarySearches = [
  {id: 'department', path: '/api/departments/map', title: 'Límites departamentales',
    prompt: 'Selecciona un departamento', plural: 'departamentos'},
  {id: 'basin', path: '/api/basins/map', title: 'Límites hidrográficos',
    prompt: 'Selecciona una unidad hidrográfica', plural: 'unidades hidrográficas'},
];
const zoneSeries = [
  {key: 'mean', label: 'Promedio'}, {key: 'min', label: 'Mínimo'},
  {key: 'max', label: 'Máximo'}, {key: 'median', label: 'Mediana'},
];

async function inspect(lat, lon, center = false, zone) {
  if (!current || !day()) return status('Selecciona un producto y una fecha.', true);
  const sequence = ++pointSequence;
  activePointRequest?.abort(); activePointRequest = new AbortController();
  const {signal} = activePointRequest;
  const layer = current.id;
  view.closePopup();
  if (center) view.locate(lat, lon);
  if (dataView() === 'series') return showRecentSeries(lat, lon, zone, signal);
  const anomaly = dataView() === 'anomaly';
  if (anomaly && !anomalyReference()) return;
  status('Consultando el píxel…');
  try {
    const url = anomaly
      ? '/api/anomaly?' + new URLSearchParams({layer, date: day(), lat, lon})
      : pointURL(layer, day(), lat, lon, style.palette, dataView() !== 'period');
    const result = await request(url, {signal});
    if (sequence !== pointSequence) return;
    view.showValue(lat, lon, result, zone && (() => openZoneHistory(zone)));
    status(result.value === null ? (anomaly ? 'La comparación requiere datos válidos en ambos días.'
      : 'Sin datos válidos en esta ubicación para la fecha seleccionada.') : '');
  } catch (error) {
    if (error.name !== 'AbortError' && sequence === pointSequence) status(error.message, true);
  }
}

async function showRecentSeries(lat, lon, zone, signal) {
  const {start, end} = current.recent;
  const params = new URLSearchParams({layer: current.id, start, end});
  const name = zone ? element(zone.id).selectedOptions[0].textContent : 'Serie de humedad del suelo';
  const {popup, chart} = view.openHistoryPopup({lat, lng: lon}, name,
    [productLabel(current), `${dateLabel(start)} – ${dateLabel(end)}`], true);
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
    if (!signal.aborted) drawHistory(chart, rows, zone ? zoneSeries : [{key: 'value', label: 'Humedad'}]);
  } catch {
    if (!signal.aborted) chart.textContent = 'No se pudo cargar la serie de los últimos siete días.';
  }
  if (!signal.aborted) popup.update();
}

function drawAnomalyLegend() {
  const legend = element('legend');
  legend.hidden = false;
  legend.classList.remove('legend-percentiles');
  element('legend-title').textContent = 'Cambio de humedad';
  element('legend-unit').textContent = 'm³/m³';
  element('legend-gradient').style.background = 'linear-gradient(90deg, #a6431a, #f6f5ef, #2166ac)';
  element('legend-labels').replaceChildren(...['≤ −0,10', '0', '≥ +0,10'].map((text, index) => {
    const label = document.createElement('span');
    label.textContent = text;
    label.style.left = `${index * 50}%`;
    if (index === 0) label.className = 'legend-tick-start';
    if (index === 2) label.className = 'legend-tick-end';
    return label;
  }));
}

function showDay(preservePopup = false) {
  activePointRequest?.abort(); pointSequence++;
  if (!preservePopup) view.closePopup();
  if (!current || !day()) {
    rangeKey = undefined;
    view.clearRaster(); element('legend').hidden = true;
    element('source-detail').textContent = 'Sin fecha disponible';
    return;
  }
  const meta = displayedMetadata()[day()], detail = product(current);
  const anomaly = dataView() === 'anomaly';
  const reference = anomaly ? anomalyReference() : null;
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
  if (anomaly && !reference) {
    view.clearRaster();
    element('legend').hidden = true;
  } else if (anomaly) {
    view.setRaster(current.id, day(), rasterStyle, `${meta.revision}|${displayedMetadata()[reference].revision}`, {anomaly: true});
    drawAnomalyLegend();
  } else {
    view.setRaster(current.id, day(), rasterStyle, meta.revision, {published: dataView() !== 'period'});
    drawLegend(config, style);
  }
  element('source-title').textContent = detail.info_title || meta.title;
  element('source-description').textContent = detail.info_description || `Humedad del suelo · ${meta.depth || 'profundidad según producto'}.`;
  element('source-detail').textContent = reference
    ? `${dateLabel(day())} − ${dateLabel(reference)}` : dateLabel(day());
  element('sample-note').hidden = !meta.is_demo;
  element('date-info').textContent = (meta.timezone === 'America/Lima' ? 'Día calendario de Perú · UTC−5.' : `Día: ${meta.timezone || 'según producto'}.`);
  const dates = displayedDates(), index = dates.indexOf(day());
  const fixedDate = anomaly || dataView() === 'series';
  element('date').disabled = fixedDate;
  element('previous').disabled = fixedDate || index <= 0;
  element('next').disabled = fixedDate || index >= dates.length - 1;
  status('');
  const selected = view.getSelected();
  if (selected && !preservePopup) inspect(selected.lat, selected.lon);
}

function chooseDataView(preferredDate, preservePopup = false) {
  const dates = displayedDates();
  const mode = dataView();
  const selected = mode === 'anomaly' || mode === 'series' ? current.recent.end
    : dates.includes(preferredDate) ? preferredDate : mode === 'period' ? current.latest_daily : current.recent.end;
  options(element('date'), dates.map(value => ({value, label: dateLabel(value)})), selected);
  element('data-view-info').textContent = {
    daily: 'Últimos siete días calendario. Solo se muestran fechas con datos.',
    series: 'Selecciona un punto, departamento o cuenca para ver su serie de siete días.',
    anomaly: anomalyReference() ? 'Cambio absoluto frente al día anterior inmediato.'
      : 'Comparación no disponible. Se requieren datos comparables del día anterior inmediato.',
    period: '',
  }[mode];
  showDay(preservePopup);
}

function chooseLayer(preferredDate, preservePopup = false) {
  const previousLayer = current?.id;
  current = layers.find(item => item.id === element('layer').value);
  temporal.update(current?.dates || [], current?.id === previousLayer);
  if (!current) {
    options(element('data-view'), []);
    element('data-view-info').textContent = '';
    element('date').replaceChildren(); element('date').disabled = true;
    element('previous').disabled = element('next').disabled = true;
    element('product-description').textContent = 'No hay productos publicados.';
    element('product-adjustment').textContent = '';
    showDay(); return status('Importa un ráster o ejecuta la demostración para comenzar.', true);
  }
  const detail = product(current);
  element('product-description').textContent = detail.description || current.description || 'Descripción del producto pendiente de definir.';
  element('product-adjustment').textContent = detail.adjustment || '';
  const views = [
    {value: 'daily', label: 'Día por día · 7 días'},
    {value: 'series', label: 'Serie temporal · 7 días'},
    {value: 'anomaly', label: 'Anomalía del último día'},
  ];
  if (current.period_active) views.push({value: 'period', label: 'Periodo incorporado'});
  const preferredView = preservePopup && current.period_active ? 'period' : dataView();
  options(element('data-view'), views, preferredView);
  chooseDataView(preferredDate, preservePopup);
}

async function loadCatalog({latest = false, preservePopup = false} = {}) {
  const selectedLayer = current?.id, selectedDate = day();
  const wasLatest = selectedDate === (current?.recent.end);
  element('refresh').disabled = true; element('refresh').setAttribute('aria-busy', 'true');
  try {
    const [catalog, updatedConfig] = await Promise.all([request('/api/catalog'), request('/api/config')]);
    config = updatedConfig; layers = catalog.layers;
    const preferred = layers.find(item => item.id === selectedLayer)?.id || layers.find(item => !item.is_demo)?.id || layers[0]?.id;
    options(element('layer'), layers.map(item => ({value: item.id, label: productLabel(item)})), preferred);
    const sameLayer = preferred === selectedLayer;
    chooseLayer(sameLayer && !wasLatest && !latest ? selectedDate : undefined, preservePopup);
    element('clear-period').hidden = !layers.some(layer => layer.period_active);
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
      view.selectBoundary(id, Number(select.value), true);
    });
  } catch {
    options(select, [], '');
    element(`${id}-status`).textContent = `No se pudieron cargar los datos de ${plural}.`;
  }
}

async function openZoneHistory({id, index, latlng}) {
  const {start, end, error} = temporal.range();
  resetPointSearch();
  if (!current) return status('Selecciona un producto para consultar el historial.', true);
  const name = element(id).selectedOptions[0].textContent;
  const {popup, chart} = view.openHistoryPopup(latlng, name, error ? [] : [productLabel(current), `${start} a ${end}`]);
  chart.textContent = error ? 'Configura el periodo en Análisis temporal.' : 'Cargando gráfico…';
  popup.update();
  if (error) return;
  const controller = new AbortController();
  const {signal} = controller;
  zonePopup = {id, popup};
  popup.once('remove', () => {
    controller.abort();
    if (zonePopup?.popup === popup) zonePopup = undefined;
  });
  try {
    const params = new URLSearchParams({layer: current.id, kind: id, index, start, end});
    const rows = await request('/api/history/zone?' + params, {signal});
    if (!signal.aborted) drawHistory(chart, rows, zoneSeries);
  } catch {
    if (!signal.aborted) chart.textContent = 'No se pudo cargar el historial del área seleccionada.';
  }
  if (!signal.aborted) popup.update();
}

function resetPointSearch() {
  activePointRequest?.abort();
  pointSequence++;
  view.clearPoint();
  status('');
}

async function start() {
  initTheme();
  config = await request('/api/config'); view = createMap(config);
  temporal = temporalAnalysis(view, () => current && {id: current.id, label: productLabel(current)}, resetPointSearch,
    () => loadCatalog({latest: true, preservePopup: true}));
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
  element('data-view').addEventListener('change', () => {
    if (current) chooseDataView();
  });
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
    if (zonePopup?.id === search.id) zonePopup.popup.close();
  });
  view.map.on('boundaryselect', event => {
    const {id, index, latlng} = event;
    if (temporal.select(latlng)) return;
    element(id).value = String(index);
    view.selectBoundary(id, index, false);
    inspect(latlng.lat, latlng.lng, false, event);
  });
  view.map.on('click', ({latlng}) => {
    if (!temporal.select(latlng)) inspect(latlng.lat, latlng.lng);
  });
  element('refresh').addEventListener('click', () => loadCatalog().catch(error => status(error.message, true)));
  element('clear-period').addEventListener('click', async () => {
    const button = element('clear-period');
    button.disabled = true;
    try {
      await post('/api/temporal/clear', {});
      await loadCatalog({latest: true});
    } catch (error) {
      status(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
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
