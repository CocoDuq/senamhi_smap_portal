export const element = id => document.getElementById(id);
export function status(text = '', error = false) {
  element('status').textContent = text;
  element('status').classList.toggle('error', error);
}
export function options(select, items, selected) {
  select.replaceChildren(...items.map(item => {
    const option = document.createElement('option');
    option.value = item.value; option.textContent = item.label; return option;
  }));
  select.disabled = !items.length;
  if (items.some(item => item.value === selected)) select.value = selected;
}
export function automaticMaximum(maximum) {
  if (!Number.isFinite(maximum)) return 1;
  // Los GeoTIFF float32 pueden representar una décima exacta ligeramente por encima.
  return Math.min(1, Math.max(0.1, Math.ceil(maximum * 10 - 1e-6) / 10));
}

export function drawLegend(config, style) {
  const legend = element('legend');
  legend.hidden = false;
  const {colors, breaks} = config.palettes[style.palette];
  legend.classList.toggle('legend-percentiles', Boolean(breaks));
  element('legend-title').textContent = breaks ? 'Percentiles de humedad' : 'Humedad volumétrica';
  element('legend-unit').textContent = breaks ? '' : 'm³/m³';
  const width = 100 / colors.length;
  const stops = breaks ? colors.map((color, i) => `${color} ${i * width}% ${(i + 1) * width}%`) : colors;
  element('legend-gradient').style.background = `linear-gradient(90deg in srgb, ${stops.join(',')})`;
  const ticks = [];
  function addTick(value, position) {
    const label = document.createElement('span');
    label.textContent = value;
    label.style.left = `${position}%`;
    label.classList.toggle('legend-tick-start', position < 0.01);
    label.classList.toggle('legend-tick-end', position > 99.99);
    ticks.push(label);
  }
  if (breaks) {
    breaks.forEach((value, index) => addTick(value, index * width));
  } else {
    for (let tenth = Math.ceil(style.min * 10); tenth <= Math.floor(style.max * 10); tenth++) {
      const value = tenth / 10;
      addTick(value.toFixed(1).replace('.', ','), (value - style.min) / (style.max - style.min) * 100);
    }
  }
  element('legend-labels').replaceChildren(...ticks);
}

export function styleIsValid() {
  const minimum = element('minimum'), maximum = element('maximum');
  const min = Number(minimum.value), max = Number(maximum.value);
  const rangeDisabled = element('volumetric-options').disabled;
  const wrongStep = minimum.validity.stepMismatch || maximum.validity.stepMismatch;
  const valid = rangeDisabled || (minimum.validity.valid && maximum.validity.valid && min < max);
  element('apply-style').disabled = !valid;
  for (const field of [minimum, maximum]) field.setAttribute('aria-invalid', String(!valid));
  element('style-error').textContent = valid ? '' : wrongStep
    ? 'Usa valores en pasos de 0.1.' : 'Se requiere 0.0 ≤ mínimo < máximo ≤ 1.0.';
  return valid;
}

export function bindUnitInterval(field) {
  let lastValid = field.value;
  field.addEventListener('keydown', event => {
    if (['e', 'E', '+', '-'].includes(event.key)) event.preventDefault();
  });
  field.addEventListener('input', () => {
    if (field.value === '' && !field.validity.badInput) { styleIsValid(); return; }
    const value = Number(field.value);
    if (field.validity.badInput || !Number.isFinite(value) || value < 0 || value > 1) {
      field.value = lastValid;
      styleIsValid();
      element('style-error').textContent = 'Solo se permiten valores entre 0 y 1.';
      return;
    }
    if (!field.validity.stepMismatch) lastValid = value.toFixed(1);
    styleIsValid();
  });
  field.addEventListener('blur', () => {
    if (field.validity.valid) field.value = Number(field.value).toFixed(1);
  });
  // Los reinicios programáticos del formulario también actualizan el último valor aceptado.
  field.addEventListener('athena:range-reset', () => { lastValid = field.value; });
}
