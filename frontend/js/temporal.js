import {request} from './api.js';
import {element} from './controls.js';
import {drawHistory} from './history-chart.js';

const DAY_MS = 86400000;

export function temporalAnalysis(view, getProduct, beforeQuery) {
  const startInput = element('temporal-start'), endInput = element('temporal-end');
  const toggle = element('temporal-select'), message = element('temporal-status');
  let picking = false;

  function range() {
    const start = startInput.value, end = endInput.value;
    if (startInput.disabled || !start || !end) return {error: 'Selecciona las dos fechas disponibles.'};
    if (!startInput.validity.valid || !endInput.validity.valid) return {error: 'Elige fechas dentro del historial disponible.'};
    const days = (Date.parse(end) - Date.parse(start)) / DAY_MS + 1;
    if (days < 1 || days > 90) return {error: 'El periodo debe incluir entre 1 y 90 días calendario.'};
    return {start, end};
  }

  function setPicking(active) {
    picking = active;
    const {error} = range();
    toggle.disabled = Boolean(error);
    toggle.setAttribute('aria-pressed', String(active));
    toggle.textContent = active ? 'Cancelar selección' : 'Seleccionar punto en el mapa';
    view.map.getContainer().classList.toggle('selecting-temporal-point', active);
    message.textContent = active ? 'Haz clic en el mapa para consultar el píxel.' : error || '';
  }

  toggle.addEventListener('click', () => {
    if (range().error) return;
    setPicking(!picking);
    if (picking && window.matchMedia('(max-width: 700px)').matches) {
      view.map.getContainer().scrollIntoView({block: 'start'});
    }
  });
  document.addEventListener('keydown', event => {
    if (picking && event.key === 'Escape') setPicking(false);
  });
  for (const input of [startInput, endInput]) input.addEventListener('change', () => setPicking(false));
  element('temporal-section').addEventListener('toggle', event => {
    if (!event.target.open) setPicking(false);
  });

  async function query(latlng, product, start, end) {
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
    progress.append(indicator, 'Procesando información de humedad del suelo. Esta operación puede tardar unos minutos');
    chart.append(progress);
    popup.update();
    const controller = new AbortController();
    popup.once('remove', () => controller.abort());
    try {
      const params = new URLSearchParams({layer: product.id, lat, lon, start, end});
      const rows = await request('/api/history/point?' + params, {signal: controller.signal});
      if (controller.signal.aborted) return;
      drawHistory(chart, rows, [{key: 'value', label: 'Humedad diaria'}]);
      const count = document.createElement('p');
      count.textContent = `${rows.filter(row => Number.isFinite(row.value)).length} de ${rows.length} días con información disponible`;
      const download = document.createElement('button');
      download.type = 'button'; download.className = 'outline-button'; download.textContent = 'Descargar CSV';
      download.addEventListener('click', () => downloadCSV(rows, lat, lon, product, start, end));
      chart.append(count, download);
    } catch (error) {
      if (controller.signal.aborted) return;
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
        input.min = dates[0] || '';
        input.max = dates.at(-1) || '';
        input.value = preserve && previous >= input.min && previous <= input.max ? previous : input.max;
      }
      setPicking(false);
    },
    select(latlng) {
      if (!picking) return false;
      const product = getProduct(), {start, end, error} = range();
      setPicking(false);
      if (product && !error) query(latlng, product, start, end);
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
