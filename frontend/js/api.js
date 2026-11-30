export async function request(path, options = {}) {
  const response = await fetch(path, {cache: 'no-store', ...options});
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Error HTTP ${response.status}`);
  return payload;
}
export function pointURL(layer, date, lat, lon, mode) {
  const params = new URLSearchParams({layer, date, lat, lon});
  if (mode === 'percentiles') params.set('mode', mode);
  return '/api/point?' + params;
}
