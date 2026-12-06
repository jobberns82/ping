// Thema vóór het tekenen instellen, zodat er geen lichte flits is
(function () {
  var t = null;
  try { t = localStorage.getItem('ping-thema'); } catch (e) { /* geen opslag */ }
  if (t !== 'light' && t !== 'dark') t = window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', t);
})();
