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
export const paletteGradient = palette => `linear-gradient(90deg, ${palette.colors.join(',')})`;

export function drawLegend(config, style) {
  element('legend').hidden = false;
  element('legend-gradient').style.background = paletteGradient(config.palettes[style.palette]);
  element('legend-labels').replaceChildren(...Array.from({length: 5}, (_, i) => {
    const label = document.createElement('span');
    label.textContent = (style.min + (style.max - style.min) * i / 4).toFixed(2); return label;
  }));
}

export function styleIsValid() {
  const minimum = element('minimum'), maximum = element('maximum');
  const min = Number(minimum.value), max = Number(maximum.value);
  const valid = minimum.value !== '' && maximum.value !== '' && Number.isFinite(min) && Number.isFinite(max) && 0 <= min && min < max && max <= 1;
  element('apply-style').disabled = !valid;
  for (const field of [minimum, maximum]) field.setAttribute('aria-invalid', String(!valid));
  element('style-error').textContent = valid ? '' : 'Se requiere 0 ≤ mínimo < máximo ≤ 1.';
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
    lastValid = field.value;
    styleIsValid();
  });
  // Los reinicios programáticos del formulario también actualizan el último valor aceptado.
  field.addEventListener('athena:range-reset', () => { lastValid = field.value; });
}
