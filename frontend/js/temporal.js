import {post, request, requestId} from './api.js';
import {element} from './controls.js';
import {drawHistory} from './history-chart.js';

const DAY_MS = 86400000;
const wait = delay => new Promise(resolve => setTimeout(resolve, delay));

async function retryConnection(operation, signal, onRetry) {
  for (let attempt = 0; ; attempt++) {
    if (signal.aborted) throw signal.reason;
    try {
      return await operation();
    } catch (error) {
      if (signal.aborted || !error.retryable) throw error;
      if (attempt === 4) throw new Error('Se interrumpió la conexión con el servidor. Vuelve a solicitar la serie cuando el servicio esté disponible.');
      onRetry();
      await wait(1000 * 2 ** attempt);
    }
  }
}

export function temporalAnalysis(view, getProduct, beforeQuery, onPublished) {
  const startInput = element('temporal-start'), endInput = element('temporal-end');
  const toggle = element('temporal-series'), choices = element('temporal-options'), message = element('temporal-status');
  const modes = [['view', element('temporal-view')], ['publish', element('temporal-publish')]];
  let picking;

  function range() {
    const start = startInput.value, end = endInput.value;
    if (startInput.disabled || !start || !end) return {error: 'Selecciona la fecha inicial y la fecha final.'};
    const days = (Date.parse(end) - Date.parse(start)) / DAY_MS + 1;
    if (!Number.isFinite(days) || days < 1 || days > 90) return {error: 'El periodo debe incluir entre 1 y 90 días calendario.'};
    return {start, end};
  }

  function setPicking(mode) {
    picking = mode;
    const {error} = range();
    toggle.disabled = Boolean(error);
    for (const [value, button] of modes) button.setAttribute('aria-pressed', String(value === mode));
    view.map.getContainer().classList.toggle('selecting-temporal-point', Boolean(mode));
    message.textContent = mode ? 'Haz clic en el mapa para consultar el píxel.' : error || '';
  }

  function closeChoices() {
    choices.hidden = true;
    toggle.setAttribute('aria-expanded', 'false');
    toggle.textContent = 'Serie temporal';
    setPicking();
  }

  toggle.addEventListener('click', () => {
    if (range().error) return;
    if (!choices.hidden) return closeChoices();
    choices.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    toggle.textContent = 'Cancelar selección';
  });
  for (const [mode, button] of modes) button.addEventListener('click', () => {
    if (range().error) return closeChoices();
    setPicking(mode);
    if (window.matchMedia('(max-width: 700px)').matches) view.map.getContainer().scrollIntoView({block: 'start'});
  });
  document.addEventListener('keydown', event => {
    if (!choices.hidden && event.key === 'Escape') closeChoices();
  });
  for (const input of [startInput, endInput]) input.addEventListener('change', closeChoices);
  element('temporal-section').addEventListener('toggle', event => {
    if (!event.target.open) closeChoices();
  });

  async function query(latlng, product, start, end, publish) {
    beforeQuery();
    const {lat, lng: lon} = view.map.wrapLatLng(latlng);
    const {popup, chart} = view.openHistoryPopup(latlng, product.label, [
      `Latitud ${lat.toFixed(5)} · Longitud ${lon.toFixed(5)}`,
      `${start} a ${end}`,
    ]);
    const progress = document.createElement('div');
    progress.className = 'history-progress';
    const indicator = document.createElement('progress');
    indicator.setAttribute('aria-label', 'Procesando la serie temporal');
    const processingMessage = 'Procesando información de humedad del suelo. Esta operación puede tardar unos minutos';
    const progressMessage = document.createElement('span');
    progressMessage.textContent = processingMessage;
    const onRetry = () => { progressMessage.textContent = 'Reconectando con el servidor…'; };
    progress.append(indicator, progressMessage);
    chart.append(progress);
    popup.update();
    const controller = new AbortController();
    if (!publish) popup.once('remove', () => controller.abort());
    try {
      const {signal} = controller;
      const body = {layer: product.id, lat, lon, start, end, publish, request_id: requestId()};
      const {job} = await retryConnection(() => post('/api/temporal/jobs', body, signal), signal, onRetry);
      let result;
      do {
        try {
          result = await retryConnection(() => request(`/api/temporal/jobs/${job}`, {signal}), signal, onRetry);
        } catch (error) {
          if (error.status === 404) throw new Error('El servidor ya no conserva este análisis. Vuelve a solicitar la serie.');
          throw error;
        }
        progressMessage.textContent = processingMessage;
        indicator.max = result.total;
        indicator.value = result.processed;
        if (result.state === 'running') await wait(1400);
      } while (result.state === 'running' && !signal.aborted);
      if (controller.signal.aborted) return;
      if (result.state === 'error') throw new Error(result.error);
      const {rows} = result;
      if (publish) await onPublished();
      if (!popup.isOpen()) return;
      drawHistory(chart, rows, [{key: 'value', label: 'Humedad diaria'}]);
      const count = document.createElement('p');
      count.textContent = `${rows.filter(row => Number.isFinite(row.value)).length} de ${rows.length} días con información disponible`;
      const download = document.createElement('button');
      download.type = 'button'; download.className = 'outline-button'; download.textContent = 'Descargar CSV';
      download.addEventListener('click', () => downloadCSV(rows, lat, lon, product, start, end));
      chart.append(count, download);
    } catch (error) {
      if (controller.signal.aborted || !popup.isOpen()) return;
      chart.textContent = error.message;
    }
    popup.options.autoPan = view.map.getBounds().contains(latlng);
    popup.update();
  }

  return {
    range,
    update(dates, preserve) {
      for (const input of [startInput, endInput]) {
        const previous = input.value;
        input.disabled = !dates.length;
        input.value = preserve && previous ? previous : dates.at(-1) || '';
      }
      closeChoices();
    },
    select(latlng) {
      if (!picking) return false;
      const product = getProduct(), {start, end, error} = range();
      const publish = picking === 'publish';
      closeChoices();
      if (product && !error) query(latlng, product, start, end, publish);
      return true;
    },
  };
}

function downloadCSV(rows, lat, lon, product, start, end) {
  const label = `"${product.label.replaceAll('"', '""')}"`;
  const lines = ['Date,Latitude,Longitude,Product,SM_m3m3',
    ...rows.map(({date, value}) => [date, lat, lon, label, value ?? ''].join(','))];
  const url = URL.createObjectURL(new Blob([lines.join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = `athena-${product.id}-${start}-${end}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
