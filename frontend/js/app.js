import {request, pointURL} from './api.js';
import {createMap} from './map.js';
import {element, options, drawLegend, paletteGradient, status, bindUnitInterval, styleIsValid} from './controls.js';
import {initTheme} from './theme.js';

let config, view, layers = [], current, activePointRequest;
let pointSequence = 0;
let timelapseTimer;
const visiblePalettes = ['cividis', 'magma', 'mako', 'turbo', 'viridis'];
const defaultPalette = 'viridis';
let style = {palette: defaultPalette, min: 0, max: 1, opacity: 0.85};
const knownVectors = new Map();
const day = () => element('date').value;
const dateLabel = value => new Intl.DateTimeFormat('es-PE', {day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'}).format(new Date(value + 'T12:00:00Z'));
const product = item => config.products?.[item.id] || {};
const productLabel = item => product(item).label || item.title;
const boundarySearches = [
  {id: 'department', path: '/api/departments/map', title: 'Límites departamentales',
    prompt: 'Selecciona un departamento', plural: 'departamentos'},
  {id: 'basin', path: '/api/basins/map', title: 'Límites hidrográficos',
    prompt: 'Selecciona una unidad hidrográfica', plural: 'unidades hidrográficas', visible: true},
];

async function inspect(lat, lon, center = false) {
  if (!current || !day()) return status('Selecciona un producto y una fecha.', true);
  const sequence = ++pointSequence;
  activePointRequest?.abort(); activePointRequest = new AbortController();
  view.closePopup();
  if (center) view.locate(lat, lon);
  status('Consultando el píxel…');
  try {
    const result = await request(pointURL(current.id, day(), lat, lon), {signal: activePointRequest.signal});
    if (sequence !== pointSequence) return;
    view.showValue(lat, lon, result.value);
    status(result.value === null ? 'Sin datos válidos en esta ubicación para la fecha seleccionada.' : '');
  } catch (error) {
    if (error.name !== 'AbortError' && sequence === pointSequence) status(error.message, true);
  }
}

function showDay() {
  activePointRequest?.abort(); pointSequence++;
  view.closePopup();
  if (!current || !day()) {
    view.clearRaster(); element('legend').hidden = true;
    element('source-detail').textContent = 'Sin fecha disponible';
    return;
  }
  const meta = current.metadata_by_date[day()], detail = product(current);
  view.setRaster(current.id, day(), style, meta.revision);
  drawLegend(config, style);
  element('source-title').textContent = detail.info_title || meta.title;
  element('source-description').textContent = detail.info_description || `Humedad del suelo · ${meta.depth || 'profundidad según producto'}.`;
  element('source-detail').textContent = dateLabel(day());
  element('sample-note').hidden = !meta.is_demo;
  element('date-info').textContent = (meta.timezone === 'America/Lima' ? 'Día calendario de Perú · UTC−5.' : `Día: ${meta.timezone || 'según producto'}.`);
  const index = current.dates.indexOf(day());
  element('previous').disabled = index <= 0;
  element('next').disabled = index >= current.dates.length - 1;
  status('');
  const selected = view.getSelected();
  if (selected) inspect(selected.lat, selected.lon);
}

function stopTimelapse() {
  clearInterval(timelapseTimer);
  timelapseTimer = undefined;
  element('timelapse-toggle').textContent = 'Reproducir';
}

function validateTimelapse() {
  const start = element('timelapse-start').value, end = element('timelapse-end').value;
  element('timelapse-toggle').disabled = !start || !end || start >= end;
  element('timelapse-status').textContent = start && end && start >= end
    ? 'Selecciona una fecha de fin posterior a la de inicio.' : '';
}

function setTimelapseDates(dates, keepRange) {
  stopTimelapse();
  const choices = dates.map(value => ({value, label: dateLabel(value)}));
  for (const [id, fallback] of [['timelapse-start', dates[0]], ['timelapse-end', dates.at(-1)]]) {
    const select = element(id);
    options(select, choices, keepRange && dates.includes(select.value) ? select.value : fallback);
    select.disabled = dates.length < 2;
  }
  validateTimelapse();
  if (dates.length < 2) element('timelapse-status').textContent = 'Se necesitan dos fechas disponibles para reproducir.';
}

function toggleTimelapse() {
  if (timelapseTimer !== undefined) return stopTimelapse();
  const start = element('timelapse-start').value, end = element('timelapse-end').value;
  const frames = current.dates.filter(date => date >= start && date <= end);
  let frame = 0, shownAt;
  function renderFrame() {
    element('date').value = frames[frame];
    showDay();
    shownAt = performance.now();
  }
  renderFrame();
  element('timelapse-toggle').textContent = 'Detener';
  timelapseTimer = setInterval(() => {
    const elapsed = performance.now() - shownAt;
    if (elapsed < 850 || (view.rasterLoading() && elapsed < 8000)) return;
    if (frame === frames.length - 1) return stopTimelapse();
    frame++;
    renderFrame();
  }, 150);
}

function chooseLayer(preferredDate, resetStyle = true) {
  current = layers.find(item => item.id === element('layer').value);
  setTimelapseDates(current?.dates || [], !resetStyle);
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
  options(element('date'), current.dates.map(value => ({value, label: dateLabel(value)})), preferredDate || current.dates.at(-1));
  if (resetStyle) {
    const range = detail.default_range || [0, 1];
    const palette = visiblePalettes.includes(current.palette) ? current.palette : defaultPalette;
    style = {...style, palette, min: range[0], max: range[1]};
    element('minimum').value = style.min; element('maximum').value = style.max;
    element('palette').value = style.palette;
    updatePalettePreview();
    for (const id of ['minimum', 'maximum']) element(id).dispatchEvent(new Event('athena:range-reset'));
  }
  styleIsValid(); showDay();
}

async function loadCatalog() {
  const selectedLayer = current?.id, selectedDate = day();
  const wasLatest = selectedDate === current?.dates.at(-1);
  element('refresh').disabled = true; element('refresh').setAttribute('aria-busy', 'true');
  try {
    const [catalog, updatedConfig] = await Promise.all([request('/api/catalog'), request('/api/config')]);
    config = updatedConfig; layers = catalog.layers;
    const preferred = layers.find(item => item.id === selectedLayer)?.id || layers.find(item => !item.is_demo)?.id || layers[0]?.id;
    options(element('layer'), layers.map(item => ({value: item.id, label: productLabel(item)})), preferred);
    const sameLayer = preferred === selectedLayer;
    chooseLayer(sameLayer && !wasLatest ? selectedDate : undefined, !sameLayer);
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

async function loadBoundarySearch({id, path, title, prompt, plural, visible}) {
  const select = element(id);
  try {
    const units = view.setBoundaries(id, title, await request(path, {cache: 'default'}), visible);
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
      if (!select.value) return view.clearBoundary();
      resetPointSearch();
      view.fitBoundary(id, Number(select.value));
    });
  } catch {
    options(select, [], '');
    element(`${id}-status`).textContent = `No se pudieron cargar los datos de ${plural}.`;
  }
}

function resetPointSearch() {
  activePointRequest?.abort();
  pointSequence++;
  view.clearPoint();
  status('');
}

function updatePalettePreview() {
  const palette = config.palettes[element('palette').value];
  element('palette-preview').style.background = paletteGradient(palette);
}

async function start() {
  initTheme();
  config = await request('/api/config'); view = createMap(config);
  options(element('palette'), visiblePalettes.map(value => ({value, label: config.palettes[value].title})), defaultPalette);
  updatePalettePreview();
  element('palette').addEventListener('change', updatePalettePreview);
  for (const id of ['minimum', 'maximum']) bindUnitInterval(element(id));
  new ResizeObserver(([entry]) => {
    document.documentElement.style.setProperty('--header-height', `${entry.target.getBoundingClientRect().height}px`);
  }).observe(document.querySelector('.topbar'));
  element('layer').addEventListener('change', () => chooseLayer());
  element('date').addEventListener('change', () => { stopTimelapse(); showDay(); });
  for (const id of ['timelapse-start', 'timelapse-end']) element(id).addEventListener('change', () => {
    stopTimelapse(); validateTimelapse();
  });
  element('timelapse-toggle').addEventListener('click', toggleTimelapse);
  for (const [id, step] of [['previous', -1], ['next', 1]]) element(id).addEventListener('click', () => {
    if (!current) return;
    const index = current.dates.indexOf(day()) + step;
    if (index >= 0 && index < current.dates.length) {
      stopTimelapse(); element('date').value = current.dates[index]; showDay();
    }
  });
  element('style-form').addEventListener('submit', event => {
    event.preventDefault();
    if (!styleIsValid()) return;
    style = {palette: element('palette').value, min: Number(element('minimum').value), max: Number(element('maximum').value), opacity: Number(element('opacity').value) / 100};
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
    if (search) element(search.id).value = '';
  });
  view.map.on('click', event => inspect(event.latlng.lat, event.latlng.lng));
  element('refresh').addEventListener('click', () => loadCatalog().catch(error => status(error.message, true)));
  document.addEventListener('raster-error', () => status('No se pudo dibujar el ráster. Revisa la conexión y el registro de Python.', true));
  document.addEventListener('basemap-error', () => status('El mapa base no respondió. Puedes elegir otro desde el control de capas.', true));
  await loadCatalog();
  await Promise.all(boundarySearches.map(loadBoundarySearch));
}
start().catch(error => status('No se pudo iniciar ATHENA: ' + error.message, true));
