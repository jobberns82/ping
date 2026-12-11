// Thema vóór het tekenen instellen, zodat er geen lichte flits is. Keuze: auto (volgt het apparaat), light of dark.
(function () {
  var modus = null;
  try { modus = localStorage.getItem('ping-thema'); } catch (e) { /* geen opslag */ }
  if (modus !== 'light' && modus !== 'dark') modus = 'auto';
  var mq = window.matchMedia && matchMedia('(prefers-color-scheme: dark)');
  function toepassen() {
    var t = modus === 'auto' ? (mq && mq.matches ? 'dark' : 'light') : modus;
    document.documentElement.setAttribute('data-theme', t);
    window.dispatchEvent(new Event('ping-thema'));
  }
  window.pingThema = {
    modus: function () { return modus; },
    zet: function (m) {
      modus = m === 'light' || m === 'dark' ? m : 'auto';
      try { if (modus === 'auto') localStorage.removeItem('ping-thema'); else localStorage.setItem('ping-thema', modus); } catch (e) { /* niet erg */ }
      toepassen();
    }
  };
  if (mq && mq.addEventListener) mq.addEventListener('change', function () { if (modus === 'auto') toepassen(); });
  toepassen();
})();
