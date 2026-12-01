export const periodScope = sessionStorage.getItem('athena.periodScope') ||
  Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
sessionStorage.setItem('athena.periodScope', periodScope);

export async function request(path, options = {}) {
  const url = new URL(path, location.origin);
  url.searchParams.set('scope', periodScope);
  const response = await fetch(url, {cache: 'no-store', ...options});
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Error HTTP ${response.status}`);
  return payload;
}
export function post(path, body, signal) {
  return request(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({...body, scope: periodScope}), signal});
}
export function pointURL(layer, date, lat, lon, mode) {
  const params = new URLSearchParams({layer, date, lat, lon});
  if (mode === 'percentiles') params.set('mode', mode);
  return '/api/point?' + params;
}
