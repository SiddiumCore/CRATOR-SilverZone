// Run before styles are loaded so the first paint uses the saved theme.
(() => {
  let theme = 'dark';
  try {
    const saved = localStorage.getItem('crator-site-theme');
    if (saved === 'light' || saved === 'dark') theme = saved;
  } catch {}
  document.documentElement.dataset.theme = theme;
})();
