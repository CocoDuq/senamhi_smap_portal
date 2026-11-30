/* Se ejecuta antes del CSS para evitar un destello al recuperar el tema. */
(() => {
  let theme;
  try { theme = localStorage.getItem('athena.theme'); } catch {}
  if (theme !== 'light' && theme !== 'dark') theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  document.documentElement.dataset.theme = theme;
})();
