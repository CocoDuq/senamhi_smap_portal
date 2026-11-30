const svgNS = 'http://www.w3.org/2000/svg';
const axisDate = new Intl.DateTimeFormat('es-PE', {day: '2-digit', month: 'short', timeZone: 'UTC'});
const number = new Intl.NumberFormat('es-PE', {maximumFractionDigits: 3});

function svgNode(tag, attrs = {}, label = '') {
  const node = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (label) node.textContent = label;
  return node;
}

export function drawHistory(container, rows, series) {
  const values = rows.flatMap(row => series.map(({key}) => row[key])).filter(Number.isFinite);
  if (!values.length) {
    container.textContent = 'Sin datos válidos en el periodo seleccionado.';
    return;
  }
  const start = Date.parse(rows[0].date), end = Date.parse(rows.at(-1).date), dayMs = 86400000;
  const minimum = Math.min(...values), maximum = Math.max(...values);
  const step = Math.max(0.01, Math.ceil((maximum - minimum) / 0.04) * 0.01);
  const low = Math.floor(minimum / step) * step;
  const ticks = Math.max(2, Math.ceil((maximum - low) / step));
  const high = low + ticks * step;
  const x = time => start === end ? 177 : 42 + (time - start) / (end - start) * 270;
  const y = value => 129 - (value - low) / (high - low) * 107;
  const svg = svgNode('svg', {viewBox: '0 0 325 172', role: 'group',
    'aria-label': 'Serie diaria de humedad del suelo en metros cúbicos por metro cúbico'});
  svg.append(svgNode('text', {x: 5, y: 12}, 'm³/m³'));
  for (let tick = 0; tick <= ticks; tick++) {
    const value = low + tick * step, offset = y(value);
    svg.append(svgNode('line', {x1: 42, y1: offset, x2: 312, y2: offset, class: 'history-grid'}),
      svgNode('text', {x: 37, y: offset + 3, 'text-anchor': 'end'}, number.format(value)));
  }
  const dates = start === end ? [[start, 'middle']] : [[start, 'start'], [end, 'end']];
  if (end - start >= 7 * dayMs) dates.splice(1, 0, [start + Math.floor((end - start) / (2 * dayMs)) * dayMs, 'middle']);
  for (const [time, anchor] of dates) {
    svg.append(svgNode('text', {x: x(time), y: 149, 'text-anchor': anchor}, axisDate.format(time)));
  }
  svg.append(svgNode('text', {x: 177, y: 166, 'text-anchor': 'middle'}, 'Fecha'));
  const reading = document.createElement('output');
  reading.className = 'history-reading';
  reading.textContent = 'Selecciona un punto del gráfico para ver su valor.';
  const legend = document.createElement('ul');
  legend.className = 'history-legend';
  for (const {key, label} of series) {
    const group = svgNode('g', {class: `history-${key}`});
    let previous, path = '';
    for (const row of rows) {
      const time = Date.parse(row.date), value = row[key];
      if (!Number.isFinite(value)) { previous = undefined; continue; }
      path += `${time - previous === dayMs ? 'L' : 'M'}${x(time)},${y(value)} `;
      previous = time;
      const text = `${row.date} · ${label} ${number.format(value)} m³/m³`;
      const point = svgNode('circle', {cx: x(time), cy: y(value), r: 2.6, tabindex: 0, 'aria-label': text});
      point.append(svgNode('title', {}, text));
      for (const event of ['pointerenter', 'focus', 'click']) {
        point.addEventListener(event, () => { reading.textContent = text; });
      }
      group.append(point);
    }
    group.prepend(svgNode('path', {d: path, fill: 'none'}));
    svg.append(group);
    const item = document.createElement('li');
    item.className = `history-${key}`;
    item.textContent = label;
    legend.append(item);
  }
  container.replaceChildren(svg, legend, reading);
}
