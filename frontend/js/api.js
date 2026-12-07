export function requestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
}

export const periodScope = sessionStorage.getItem('athena.periodScope') || requestId();
sessionStorage.setItem('athena.periodScope', periodScope);

class ResponseError extends Error {
  constructor(message, status, retryable = false) {
    super(message);
    this.status = status;
    this.retryable = retryable;
  }
}

export async function request(path, options = {}) {
  const url = new URL(path, location.origin);
  url.searchParams.set('scope', periodScope);
  let response, payload;
  try {
    response = await fetch(url, {cache: 'no-store', ...options});
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ResponseError('Se perdió la conexión con el visor.', 0, true);
  }
  const temporaryStatus = [408, 429, 500, 502, 503, 504].includes(response.status);
  try {
    payload = await response.json();
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ResponseError('El servidor devolvió una respuesta incompleta.', response.status, response.ok || temporaryStatus);
  }
  if (!response.ok) throw new ResponseError(payload?.error || `Error HTTP ${response.status}`, response.status, temporaryStatus);
  return payload;
}
export function post(path, body, signal) {
  return request(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({...body, scope: periodScope}), signal});
}
export function pointURL(layer, date, lat, lon, mode, published = false) {
  const params = new URLSearchParams({layer, date, lat, lon});
  if (mode === 'percentiles') params.set('mode', mode);
  if (published) params.set('published', '1');
  return '/api/point?' + params;
}
