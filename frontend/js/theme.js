export function getTheme() { return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'; }

export function setTheme(theme, persist = true) {
  if (!['light', 'dark'].includes(theme)) return;
  document.documentElement.dataset.theme = theme;
  if (persist) { try { localStorage.setItem('athena.theme', theme); } catch {} }
  document.querySelectorAll('[data-set-theme]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.setTheme === theme));
  });
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = theme === 'dark' ? '#151e2d' : '#ffffff';
  document.dispatchEvent(new CustomEvent('athena:themechange', {detail: {theme}}));
}

export function initTheme() {
  document.querySelectorAll('[data-set-theme]').forEach(button => {
    button.addEventListener('click', () => setTheme(button.dataset.setTheme));
  });
  window.addEventListener('storage', event => {
    if (event.key === 'athena.theme' && event.newValue) setTheme(event.newValue, false);
  });
  setTheme(getTheme(), false);
}
