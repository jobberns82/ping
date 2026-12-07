'use strict';
// Alles wat uit het netwerk komt (namen) wordt alleen met textContent getoond, nooit als HTML.
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var state = null, caps = null, capsAt = 0, filter = 'alles', zoek = '', periode = 'today', timer = null, open = null, sortKey = 'druk', sortDir = 1;
  try { var sv = JSON.parse(localStorage.getItem('ping.sort') || 'null'); if (sv && /^(druk|naam|ip)$/.test(sv.k) && (sv.d === 1 || sv.d === -1)) { sortKey = sv.k; sortDir = sv.d; } } catch (e) { /* geen opslag beschikbaar */ }
  var PER = {
    today: ['Verbruik vandaag', 'vandaag'], week: ['Verbruik 7 dagen', '7 dagen'], month: ['Verbruik 30 dagen', '30 dagen']
  };

  function api(path, opts) {
    opts = opts || {};
    opts.credentials = 'same-origin';
    if (opts.body) opts.headers = { 'Content-Type': 'application/json' };
    return fetch(path, opts);
  }
  function post(path, body) {
    return api(path, { method: 'POST', body: JSON.stringify(body || {}) }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || 'Mislukt'); return j; });
    });
  }

  // ---- snelheden en grootten ----
  function speed(bps) {
    var m = bps / 1e6;
    if (m >= 100) return [m.toFixed(0), 'Mbit/s'];
    if (m >= 1) return [m.toFixed(1).replace('.', ','), 'Mbit/s'];
    var k = bps / 1e3;
    if (k >= 1) return [k.toFixed(0), 'kbit/s'];
    return [Math.round(bps) + '', 'bit/s'];
  }
  function speedText(bps) { var s = speed(bps); return s[0] + ' ' + s[1]; }
  function bytesParts(n) {
    var u = ['B', 'kB', 'MB', 'GB', 'TB'], i = 0;
    while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; }
    return [(i >= 3 ? n.toFixed(1) : n.toFixed(0)).replace('.', ','), u[i]];
  }
  function bytes(n) { if (n == null) return '-'; var p = bytesParts(n); return p[0] + ' ' + p[1]; }
  function duration(s) {
    if (s == null) return '';
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return d ? d + ' d ' + h + ' u' : h ? h + ' u ' + m + ' min' : m + ' min';
  }
  function ago(t) {
    if (!t) return 'eerder';
    var s = Math.max(0, Date.now() / 1000 - t);
    if (s < 90) return 'zojuist';
    if (s < 3600) return Math.round(s / 60) + ' min geleden';
    if (s < 86400) return Math.round(s / 3600) + ' u geleden';
    return Math.round(s / 86400) + ' d geleden';
  }

  // ---- bouwstenen ----
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function icon(name) {
    var ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), u = document.createElementNS(ns, 'use');
    u.setAttribute('href', '#i-' + name);
    s.appendChild(u);
    return s;
  }
  function regel(k, v, cls) {
    var r = el('div', 'regel'); r.appendChild(el('span', null, k)); r.appendChild(el('b', cls || '', v)); return r;
  }
  function spark(values, line, fill) {
    if (!values.length) { line.setAttribute('d', ''); fill.setAttribute('d', ''); return; }
    var max = Math.max.apply(null, values.concat([1])), n = values.length;
    var d = values.map(function (v, i) {
      return (i ? 'L' : 'M') + (n === 1 ? 120 : i * 120 / (n - 1)).toFixed(1) + ' ' + (33 - (v / max) * 27).toFixed(1);
    }).join(' ');
    line.setAttribute('d', d);
    fill.setAttribute('d', d + ' L120 36 L0 36Z');
  }

  // Eigen bevestigingsvenster in plaats van confirm(), zodat het er hetzelfde uitziet
  function vraag(titel, tekst, knop, gevaar) {
    return new Promise(function (resolve) {
      var dlg = $('vraag'), ja = $('vraag-ja'), nee = $('vraag-nee');
      $('vraag-titel').textContent = titel; $('vraag-tekst').textContent = tekst;
      ja.textContent = knop || 'Doorgaan'; ja.classList.toggle('gevaar', !!gevaar);
      function klaar(v) { ja.onclick = nee.onclick = dlg.onclose = null; if (dlg.open) dlg.close(); resolve(v); }
      ja.onclick = function () { klaar(true); }; nee.onclick = function () { klaar(false); };
      dlg.onclose = function () { klaar(false); };
      dlg.showModal();
    });
  }

  // ---- sorteren ----
  function ipKey(ip) {
    var p = String(ip || '').split('.');
    if (p.length !== 4) return null;
    var n = 0;
    for (var i = 0; i < 4; i++) { var v = parseInt(p[i], 10); if (isNaN(v)) return null; n = n * 256 + v; }
    return n;
  }
  function byName(a, b) { return a.name.localeCompare(b.name, 'nl', { numeric: true, sensitivity: 'base' }); }
  function sortList(list) {
    if (sortKey === 'naam') return list.sort(function (a, b) { return sortDir * byName(a, b); });
    if (sortKey === 'ip') {
      return list.sort(function (a, b) {
        var x = ipKey(a.ip), y = ipKey(b.ip);
        if (x === null && y === null) return byName(a, b);
        if (x === null) return 1;      // zonder adres altijd onderaan
        if (y === null) return -1;
        return x === y ? byName(a, b) : sortDir * (x - y);
      });
    }
    return list;
  }
  function paintSort() {
    Array.prototype.forEach.call($('sorteer').children, function (b) {
      var k = b.getAttribute('data-s'), aan = k === sortKey;
      b.classList.toggle('aan', aan);
      b.setAttribute('aria-pressed', aan ? 'true' : 'false');
      b.textContent = { druk: 'Druk', naam: 'Naam', ip: 'IP' }[k] + (aan && k !== 'druk' ? (sortDir === 1 ? ' ↑' : ' ↓') : '');
      b.title = k === 'druk' ? 'Meest actief bovenaan' : 'Tik nogmaals om de volgorde om te draaien';
    });
  }

  // ---- lijst ----
  function matches(d) {
    if (filter === 'actief' && !(d.online && d.down_bps + d.up_bps > 0)) return false;
    if (filter === 'offline' && d.online) return false;
    if (filter === 'nieuw' && !d.new) return false;
    if (!zoek) return true;
    var hay = (d.name + ' ' + d.ip + ' ' + d.vendor + ' ' + d.router_name + ' ' + d.note).toLowerCase();
    return zoek.split(/\s+/).every(function (w) { return hay.indexOf(w) !== -1; });
  }

  function row(d, maxBps) {
    var r = el('div', 'rij' + (d.online ? '' : ' offline'));
    r.tabIndex = 0; r.setAttribute('role', 'button');
    var ico = el('div', 'ico'); ico.appendChild(icon(d.icon || 'unknown')); r.appendChild(ico);
    var naam = el('div', 'naam'), b = el('b', null, d.name);
    if (d.blocked) b.appendChild(el('span', 'badge geblokkeerd', 'Geblokkeerd'));
    else if (d.new) b.appendChild(el('span', 'badge', 'Nieuw'));
    naam.appendChild(b);
    var sub = [];
    if (d.vendor) sub.push(d.vendor); else if (d.private_mac) sub.push('Privé-adres');
    if (d.conn) sub.push(d.conn);
    if (d.note) sub.push(d.note);
    if (!d.online) sub.push('offline, ' + ago(d.last_seen));
    naam.appendChild(el('span', null, sub.join(' · '))); r.appendChild(naam);
    r.appendChild(el('div', 'ip', d.ip || '-'));
    var snel = el('div', 'snel'), bar = el('div', 'bar'), fill = el('i');
    fill.style.width = (d.online ? Math.min(100, (d.down_bps + d.up_bps) / maxBps * 100) : 0) + '%';
    bar.appendChild(fill); snel.appendChild(bar);
    var g = el('div', 'getal');
    g.appendChild(el('span', 'd', '↓ ' + speedText(d.down_bps)));
    g.appendChild(el('span', 'u', '↑ ' + speedText(d.up_bps)));
    g.appendChild(el('span', 'v', bytes(d[periode])));
    snel.appendChild(g); r.appendChild(snel);
    var tot = el('div', 'tot');
    tot.appendChild(el('b', null, bytes(d[periode])));
    tot.appendChild(el('span', null, PER[periode][1]));
    r.appendChild(tot);
    function openen() { openDevice(d.mac); }
    r.addEventListener('click', openen);
    r.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openen(); } });
    return r;
  }

  // ---- zijkolom ----
  function switchRij(titel, sub, aan, onClick) {
    var r = el('div', 'sw'), t = el('span', null, titel); t.appendChild(el('small', null, sub));
    var b = el('button', 'tg' + (aan ? ' aan' : '')); b.type = 'button';
    b.setAttribute('role', 'switch'); b.setAttribute('aria-checked', aan ? 'true' : 'false'); b.setAttribute('aria-label', titel);
    b.addEventListener('click', function () { b.disabled = true; onClick().finally(function () { b.disabled = false; }); });
    r.appendChild(t); r.appendChild(b); return r;
  }
  function fail(e) { var m = $('melding'); m.hidden = false; m.replaceChildren(el('span', null, e.message || 'Mislukt')); }

  function sidebar() {
    var box = $('snelregels'), s = state, c = caps; box.replaceChildren();
    if (!c) { $('snel').hidden = true; return; }
    var shown = 0;
    if (c.dns) {
      shown++;
      var r = el('div', 'sw'), t = el('span', null, 'DNS'); t.appendChild(el('small', null, c.dns_mode === 'provider' ? 'Van de provider' : 'Eigen DNS'));
      var k = el('div', 'keuze');
      [['eigen', 'Eigen'], ['provider', 'Provider']].forEach(function (m) {
        var b = el('button', c.dns_mode === m[0] ? 'aan' : '', m[1]); b.type = 'button';
        b.addEventListener('click', function () {
          if (c.dns_mode === m[0]) return;
          vraag('DNS wisselen naar ' + m[1].toLowerCase() + '?', (m[0] === 'provider' ? 'De router gebruikt dan het DNS van je provider en gaat om AdGuard heen: zonder filters, maar het internet blijft werken. ' : 'De router gebruikt dan weer je eigen DNS. ') + 'Het internet kan even haperen terwijl de router de wijziging doorvoert.', 'Wisselen')
            .then(function (ja) { return ja ? post('api/dns', { mode: m[0] }).then(function () { c.dns_mode = m[0]; sidebar(); }) : null; }).catch(fail);
        });
        k.appendChild(b);
      });
      r.appendChild(t); r.appendChild(k); box.appendChild(r);
    }
    if (c.reboot) {
      shown++;
      var rb = el('button', 'knop gevaar', 'Router herstarten'); rb.type = 'button';
      rb.addEventListener('click', function () {
        vraag('Router herstarten?', 'Het hele netwerk is een paar minuten weg.', 'Herstarten', true)
          .then(function (ja) { return ja ? post('api/reboot', { confirm: true }) : null; }).catch(fail);
      });
      box.appendChild(rb);
    }
    $('snel').hidden = !shown;
  }

  function routerPanel() {
    var s = state, box = $('routerregels'); box.replaceChildren();
    box.appendChild(regel('Internet toegang', s.router.internet === 'connected' ? 'Ja' : 'Nee', s.router.internet === 'connected' ? 'ok' : 'fout'));
    if (s.router.uptime != null) box.appendChild(regel('Online sinds', duration(s.router.uptime)));
    if (s.router.cpu != null) box.appendChild(regel('Processor', Math.round(s.router.cpu * 100) + '%'));
    if (s.router.mem != null) box.appendChild(regel('Geheugen', Math.round(s.router.mem * 100) + '%'));
    if (s.deco && s.deco.enabled && s.deco.nodes && s.deco.nodes.length) {
      var kop = el('div', 'kopje sub', 'Deco\'s'); box.appendChild(kop);
      s.deco.nodes.forEach(function (n) {
        var weg = n.status && n.status !== 'connected';
        box.appendChild(regel(n.name, weg ? 'Niet verbonden' : (n.internet ? 'Internet' : 'Geen internet'), weg || !n.internet ? 'fout' : 'ok'));
      });
    } else if (s.deco && s.deco.enabled && s.deco.error) box.appendChild(regel('Deco\'s', 'Niet bereikbaar', 'fout'));
    var hb = el('button', 'knop', s.hold_until ? 'Verbinden' : 'Loskoppelen'); hb.type = 'button';
    hb.title = s.hold_until ? 'Ping logt opnieuw in bij de router. Als jij in de routerpagina zit, word je uitgelogd.' : 'Ping logt uit bij de router en meet 30 minuten niet, zodat jij in de routerpagina kunt werken';
    hb.addEventListener('click', function () { hb.disabled = true; post('api/connection', { connected: !!s.hold_until }).then(tick).catch(fail); });
    box.appendChild(hb);
  }

  // ---- hoofd tekenen ----
  function render() {
    var s = state; if (!s) return;
    var stuk = !s.router.ok;
    $('live').classList.toggle('stuk', stuk || !!s.hold_until);
    $('livetekst').textContent = s.hold_until ? 'Router losgekoppeld' : stuk ? 'Router niet bereikbaar' : 'Live, elke ' + (s.interval % 1 ? s.interval : Math.round(s.interval)) + ' seconden';

    var mel = $('melding'), delen = [];
    if (s.router.error) delen.push('Router: ' + s.router.error);
    if (s.peek.enabled && s.peek.ok === false) delen.push('Peek: ' + (s.peek.error || 'niet bereikbaar') + ' (oude namen blijven getoond)');
    mel.replaceChildren();
    if (s.totals.new) {
      mel.appendChild(el('span', null, s.totals.new + (s.totals.new === 1 ? ' nieuw apparaat op je netwerk. ' : ' nieuwe apparaten op je netwerk. ')));
      var ack = el('button', 'small', 'Alles bekend'); ack.type = 'button';
      ack.addEventListener('click', function () { post('api/ack-new').then(tick).catch(fail); });
      mel.appendChild(ack);
    }
    if (delen.length) mel.appendChild(el('span', null, (s.totals.new ? ' ' : '') + delen.join(' ')));
    mel.hidden = !mel.childNodes.length;
    $('seg-nieuw').hidden = !s.totals.new;
    if (filter === 'nieuw' && !s.totals.new) setFilter('alles');

    var d = speed(s.totals.down_bps), u = speed(s.totals.up_bps);
    $('t-down').textContent = d[0]; $('t-down-u').textContent = d[1];
    $('t-up').textContent = u[0]; $('t-up-u').textContent = u[1];
    $('t-online').textContent = s.totals.online; $('t-known').textContent = 'van ' + s.totals.known;
    var tp = bytesParts(s.totals[periode]);
    $('t-per-k').textContent = PER[periode][0]; $('t-per').textContent = tp[0]; $('t-per-u').textContent = tp[1];
    spark(s.history.map(function (h) { return h.down; }), $('sp-down-l'), $('sp-down-f'));
    spark(s.history.map(function (h) { return h.up; }), $('sp-up-l'), $('sp-up-f'));

    var list = sortList(s.devices.filter(matches)), max = 1;
    s.devices.forEach(function (x) { max = Math.max(max, x.down_bps + x.up_bps); });
    var frag = document.createDocumentFragment();
    list.forEach(function (x) { frag.appendChild(row(x, max)); });
    $('lijst').replaceChildren(frag);
    $('leeg').hidden = list.length > 0;
    routerPanel(); sidebar();
  }

  function loadCaps() {
    return api('api/capabilities').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j) { caps = j; capsAt = Date.now(); } });
  }
  function tick() {
    var p = Date.now() - capsAt > 30000 ? loadCaps() : Promise.resolve();
    return p.then(function () { return api('api/state'); }).then(function (r) {
      if (r.status === 401) { showLogin(); return null; }
      return r.json();
    }).then(function (j) { if (j) { state = j; render(); } })
      .catch(function () { $('live').classList.add('stuk'); $('livetekst').textContent = 'Geen verbinding met Ping'; });
  }

  // ---- detailvenster ----

  // ---- live ----
  var liveTimer = null, liveBusy = false, liveMac = null;
  function liveStop() { if (liveTimer) clearInterval(liveTimer); liveTimer = null; liveMac = null; }
  function lijn(pts, klas) {
    var ns = 'http://www.w3.org/2000/svg', p = document.createElementNS(ns, 'polyline');
    p.setAttribute('class', klas); p.setAttribute('points', pts.join(' ')); return p;
  }
  function liveDraw(r) {
    var svg = $('live-grafiek'), nu = r.now, S = r.samples, max = 1000;   // minimaal 1 kbit/s als schaal
    S.forEach(function (x) { max = Math.max(max, x[1], x[2]); });
    var ns = 'http://www.w3.org/2000/svg', hoog = 120, dn = [], up = [];
    S.forEach(function (x) {
      var px = ((x[0] - (nu - 60)) / 60 * 600).toFixed(1);
      dn.push(px + ',' + (hoog - 4 - x[1] / max * (hoog - 12)).toFixed(1));
      up.push(px + ',' + (hoog - 4 - x[2] / max * (hoog - 12)).toFixed(1));
    });
    svg.replaceChildren();
    [0.25, 0.5, 0.75].forEach(function (f) {
      var l = document.createElementNS(ns, 'line');
      l.setAttribute('x1', '0'); l.setAttribute('x2', '600'); l.setAttribute('y1', String(hoog * f)); l.setAttribute('y2', String(hoog * f));
      svg.appendChild(l);
    });
    if (dn.length > 1) { svg.appendChild(lijn(dn, 'ld')); svg.appendChild(lijn(up, 'lu')); }
    var last = S.length ? S[S.length - 1] : [0, 0, 0];
    $('live-d').textContent = '↓ ' + speedText(last[1]); $('live-u').textContent = '↑ ' + speedText(last[2]);
    $('live-max').textContent = 'max ' + speedText(max);
    $('live-info').textContent = r.every ? 'meting elke ' + r.every.toFixed(1).replace('.', ',') + ' s' + (r.fast ? '' : ' (snel meten staat uit)') : '';
  }
  function liveStart(d) {
    liveStop();
    $('dev-live').hidden = !d.online;
    if (!d.online) return;
    liveMac = d.mac; $('live-grafiek').replaceChildren(); $('live-info').textContent = '';
    var haal = function () {
      if (liveBusy || liveMac !== d.mac) return;
      liveBusy = true;
      api('api/live/' + d.mac).then(function (r) { return r.json(); }).then(function (r) { if (liveMac === d.mac && r.samples) liveDraw(r); }).catch(function () { /* volgende ronde opnieuw */ }).finally(function () { liveBusy = false; });
    };
    haal(); liveTimer = setInterval(haal, 500);
  }

  function openDevice(mac) {
    var d = state.devices.filter(function (x) { return x.mac === mac; })[0]; if (!d) return;
    open = mac;
    $('dev-ico').replaceChildren(icon(d.icon || 'unknown'));
    $('dev-naam').textContent = d.name;
    $('dev-sub').textContent = d.online ? 'Online' : 'Offline, ' + ago(d.last_seen);
    var box = $('dev-regels'); box.replaceChildren();
    box.appendChild(regel('IP-adres', d.ip || '-'));
    box.appendChild(regel('MAC-adres', d.mac.replace(/(..)(?=.)/g, '$1:') + (d.private_mac ? ' (privé)' : '')));
    if (d.conn) box.appendChild(regel('Verbinding', d.conn));
    box.appendChild(regel('Fabrikant', d.vendor || (d.private_mac ? 'Privé-adres' : 'Onbekend')));
    if (d.router_name && d.router_name !== d.name) box.appendChild(regel('Naam bij router', d.router_name));
    if (d.note) box.appendChild(regel('Notitie', d.note));
    if (d.online) {
      box.appendChild(regel('Nu', '↓ ' + speedText(d.down_bps) + '  ↑ ' + speedText(d.up_bps)));
      if (d.online_seconds != null) box.appendChild(regel('Verbonden sinds', duration(d.online_seconds)));
    }
    box.appendChild(regel('Vandaag', bytes(d.today)));
    box.appendChild(regel('7 dagen', bytes(d.week)));
    box.appendChild(regel('30 dagen', bytes(d.month)));
    $('dev-fout').textContent = '';
    liveStart(d);
    var acts = $('dev-acties'); acts.replaceChildren();
    if (caps && caps.reserve && d.ip) {
      var v = el('button', null, 'Vast IP maken'); v.type = 'button';
      v.addEventListener('click', function () {
        vraag('Vast IP maken?', d.name + ' krijgt altijd ' + d.ip + ' van de router.', 'Vastzetten')
          .then(function (ja) { return ja ? post('api/reserve', { mac: d.mac, ip: d.ip }).then(function () { $('dev-fout').textContent = 'Vast IP ingesteld.'; }) : null; })
          .catch(function (e) { $('dev-fout').textContent = e.message; });
      });
      acts.appendChild(v);
    }
    if (caps && caps.block) {
      var bl = el('button', d.blocked ? '' : 'gevaar', d.blocked ? 'Deblokkeren' : 'Blokkeren'); bl.type = 'button';
      bl.addEventListener('click', function () {
        vraag((d.blocked ? 'Deblokkeren' : 'Blokkeren') + '?', d.blocked ? d.name + ' mag weer het internet op.' : d.name + ' kan niet meer online tot je dit terugdraait.', d.blocked ? 'Deblokkeren' : 'Blokkeren', !d.blocked)
          .then(function (ja) { return ja ? post('api/block', { mac: d.mac, blocked: !d.blocked }).then(function () { $('dev').close(); return tick(); }) : null; })
          .catch(function (e) { $('dev-fout').textContent = e.message; });
      });
      acts.appendChild(bl);
    }
    var ed = el('button', null, 'Aanpassen'); ed.type = 'button';
    ed.addEventListener('click', function () { $('dev').close(); openEdit(d); });
    acts.appendChild(ed);
    if (!d.online) {
      var fg = el('button', 'gevaar', 'Vergeten'); fg.type = 'button';
      fg.addEventListener('click', function () {
        vraag('Apparaat vergeten?', d.name + ' verdwijnt uit de lijst tot het weer op het netwerk komt. Eigen naam en notitie gaan verloren.', 'Vergeten', true)
          .then(function (ja) { return ja ? post('api/forget', { mac: d.mac }).then(function () { $('dev').close(); return tick(); }) : null; })
          .catch(function (e) { $('dev-fout').textContent = e.message; });
      });
      acts.appendChild(fg);
    }
    acts.hidden = !acts.childNodes.length;
    drawChart([]);
    $('dev').showModal();
    api('api/device/' + mac).then(function (r) { return r.json(); }).then(function (j) { if (open === mac) drawChart(j.days || []); });
  }
  function drawChart(days) {
    var svg = $('dev-grafiek'), ns = 'http://www.w3.org/2000/svg'; svg.replaceChildren();
    if (!days.length) { $('dev-van').textContent = ''; $('dev-tot').textContent = ''; return; }
    var max = Math.max.apply(null, days.map(function (x) { return x.bytes; }).concat([1]));
    days.forEach(function (x, i) {
      var h = Math.max(2, x.bytes / max * 84), r = document.createElementNS(ns, 'rect');
      r.setAttribute('x', i * 20); r.setAttribute('y', 90 - h); r.setAttribute('width', 16); r.setAttribute('height', h); r.setAttribute('rx', 3);
      if (!x.bytes) r.setAttribute('class', 'nul');
      var t = document.createElementNS(ns, 'title'); t.textContent = x.day + ': ' + bytes(x.bytes); r.appendChild(t);
      svg.appendChild(r);
    });
    var dd = days[0].day.split('-'); $('dev-van').textContent = dd[2] + '/' + dd[1]; $('dev-tot').textContent = 'vandaag';
  }
  $('devsluit').addEventListener('click', function () { $('dev').close(); });
  $('dev').addEventListener('close', function () { open = null; liveStop(); });
  $('dev').addEventListener('click', function (e) { if (e.target === this) this.close(); });

  // ---- inloggen, thema, filters ----
  function showApp() {
    document.body.classList.remove('inlog');
    $('inlog').hidden = true; $('app').hidden = false;
    tick(); clearInterval(timer); timer = setInterval(tick, 3000);
  }
  function showLogin() {
    clearInterval(timer);
    document.body.classList.add('inlog');
    $('app').hidden = true; $('inlog').hidden = false;
  }
  $('loginform').addEventListener('submit', function (e) {
    e.preventDefault();
    $('loginfout').textContent = '';
    api('api/login', { method: 'POST', body: JSON.stringify({ user: $('user').value, password: $('pass').value }) })
      .then(function (r) { return r.json().then(function (j) { return [r.ok, j]; }); })
      .then(function (a) { if (a[0]) { $('pass').value = ''; showApp(); } else $('loginfout').textContent = a[1].error || 'Inloggen mislukt'; })
      .catch(function () { $('loginfout').textContent = 'Geen verbinding'; });
  });

  function setTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('ping-thema', t); } catch (e) { /* niet erg */ }
    $('themaicoon').setAttribute('href', t === 'dark' ? '#i-sun' : '#i-moon');
  }
  setTheme(document.documentElement.getAttribute('data-theme'));
  $('themaknop').addEventListener('click', function () {
    setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
  });

  function setFilter(f) {
    filter = f;
    Array.prototype.forEach.call($('seg').children, function (c) { c.classList.toggle('aan', c.getAttribute('data-f') === f); });
  }
  $('seg').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    setFilter(b.getAttribute('data-f')); render();
  });
  $('sorteer').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    var k = b.getAttribute('data-s');
    if (k === sortKey && k !== 'druk') sortDir = -sortDir; else { sortKey = k; sortDir = 1; }
    try { localStorage.setItem('ping.sort', JSON.stringify({ k: sortKey, d: sortDir })); } catch (err) { /* niet erg */ }
    paintSort(); render();
  });
  paintSort();
  $('periode').addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    periode = b.getAttribute('data-p');
    Array.prototype.forEach.call($('periode').children, function (c) { c.classList.toggle('aan', c === b); });
    render();
  });
  $('zoek').addEventListener('input', function () { zoek = this.value.trim().toLowerCase(); render(); });

  // ---- bewerken ----
  var ICONS = ['phone', 'tablet', 'laptop', 'desktop', 'tv', 'speaker', 'printer', 'camera', 'router', 'server', 'game', 'iot', 'thermostat', 'airco', 'heater', 'fan', 'purifier', 'sensor', 'plug', 'lamp', 'lock', 'doorbell', 'vacuum', 'blinds', 'hub', 'smoke', 'solar', 'ev', 'unknown'];
  var NL = { phone: 'Telefoon', tablet: 'Tablet', laptop: 'Laptop', desktop: 'Computer', tv: 'Televisie', speaker: 'Speaker', printer: 'Printer', camera: 'Camera', router: 'Router', server: 'Server', game: 'Spelcomputer', iot: 'Slim apparaat', thermostat: 'Thermostaat', airco: 'Airco', heater: 'Kachel', fan: 'Ventilator', purifier: 'Luchtreiniger', sensor: 'Sensor', plug: 'Stekker', lamp: 'Lamp', lock: 'Slot', doorbell: 'Deurbel', vacuum: 'Stofzuiger', blinds: 'Zonwering', hub: 'Hub', smoke: 'Rookmelder', solar: 'Zonnepanelen', ev: 'Laadpaal', unknown: 'Onbekend' };
  var editMac = null, editIcon = '';
  function pickIcon(name) {
    editIcon = name;
    Array.prototype.forEach.call($('b-iconen').children, function (b) {
      var on = b.getAttribute('data-i') === name;
      b.classList.toggle('aan', on); b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
  }
  function openEdit(d) {
    editMac = d.mac;
    $('b-naam').value = d.own.name || ''; $('b-naam').placeholder = d.router_name || d.name;
    $('b-notitie').value = d.own.note || ''; $('b-notitie').placeholder = 'Bijvoorbeeld: kantoor, boven';
    var box = $('b-iconen');
    if (!box.childNodes.length) {
      ICONS.forEach(function (n) {
        var b = el('button'); b.type = 'button'; b.setAttribute('data-i', n); b.setAttribute('role', 'radio'); b.setAttribute('aria-label', NL[n] || n); b.title = NL[n] || n;
        b.appendChild(icon(n));
        b.addEventListener('click', function () { pickIcon(editIcon === n ? '' : n); });
        box.appendChild(b);
      });
    }
    pickIcon(d.own.icon || '');
    $('b-hint').textContent = 'Leeg laten gebruikt de naam uit ' + (d.in_peek ? 'Peek' : 'de router') + '. Geen icoon gekozen: Ping kiest zelf.';
    $('b-fout').textContent = '';
    $('bewerk').showModal(); $('b-naam').focus();
  }
  function saveEdit(clear) {
    var body = clear ? {} : { name: $('b-naam').value, note: $('b-notitie').value, icon: editIcon };
    post('api/device/' + editMac, body).then(function () { $('bewerk').close(); return tick(); })
      .catch(function (e) { $('b-fout').textContent = e.message; });
  }
  $('b-opslaan').addEventListener('click', function () { saveEdit(false); });
  $('b-standaard').addEventListener('click', function () { saveEdit(true); });
  $('bewerksluit').addEventListener('click', function () { $('bewerk').close(); });
  $('bewerk').addEventListener('click', function (e) { if (e.target === this) this.close(); });
  $('bewerk').addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); saveEdit(false); } });

  // ---- instellingen ----

  function datum(t) { if (!t) return 'nooit'; var x = new Date(t * 1000); return x.getDate() + '/' + (x.getMonth() + 1) + '/' + x.getFullYear(); }
  function fillProbe() {
    $('uitlees').hidden = true;
    if (!state || state.demo) return;
    var acts = $('naamacties');
    var pb = el('button', null, 'Router-DNS uitlezen'); pb.type = 'button';
    pb.addEventListener('click', function () {
      pb.disabled = true; $('naamhint').textContent = 'Bezig met uitlezen...';
      post('api/probe-wan').then(function (r) { $('uitlees').textContent = JSON.stringify(r.result, null, 1); $('uitlees').hidden = false; $('naamhint').textContent = 'Alleen gelezen, er is niets gewijzigd.'; })
        .catch(function (e) { $('naamhint').textContent = e.message; }).finally(function () { pb.disabled = false; });
    });
    acts.appendChild(pb);
    if (state.deco && state.deco.enabled) {
      var db = el('button', null, 'Deco uitlezen'); db.type = 'button';
      db.addEventListener('click', function () {
        db.disabled = true; $('naamhint').textContent = 'Bezig met uitlezen...';
        post('api/probe-deco').then(function (r) { $('uitlees').textContent = JSON.stringify(r.result, null, 1); $('uitlees').hidden = false; $('naamhint').textContent = 'Alleen gelezen, er is niets gewijzigd.'; })
          .catch(function (e) { $('naamhint').textContent = e.message; }).finally(function () { db.disabled = false; });
      });
      acts.appendChild(db);
    }
  }
  function fillNames() {
    var s = state; if (!s) return;
    var box = $('naamregels'), acts = $('naamacties'); box.replaceChildren(); acts.replaceChildren(); $('naamhint').textContent = '';
    var o = s.oui;
    box.appendChild(regel('Fabrikantenlijst', o.busy ? 'Wordt opgehaald...' : o.count ? o.count.toLocaleString('nl-NL') + ' fabrikanten, ' + datum(o.updated) : (o.error ? 'Niet opgehaald' : 'Nog niet opgehaald'), o.count ? 'ok' : 'mid'));
    if (o.error) $('naamhint').textContent = 'Fabrikantenlijst: ' + o.error;
    var up = el('button', null, 'Fabrikanten bijwerken'); up.type = 'button';
    up.addEventListener('click', function () { post('api/oui/update').then(function () { up.disabled = true; $('naamhint').textContent = 'Ophalen gestart, kijk over een minuut nog eens.'; }).catch(function (e) { $('naamhint').textContent = e.message; }); });
    acts.appendChild(up);
    if (s.peek.enabled) {
      var im = el('button', null, 'Namen uit Peek halen'); im.type = 'button';
      im.addEventListener('click', function () {
        im.disabled = true;
        post('api/import-peek').then(function (r) { $('naamhint').textContent = r.imported ? r.imported + ' apparaten overgenomen. Peek kan nu uit.' : 'Niets nieuws om over te nemen.'; return tick(); })
          .catch(function (e) { $('naamhint').textContent = e.message; }).finally(function () { im.disabled = false; });
      });
      acts.appendChild(im);
    }
  }
  function ja(v) { return v ? 'Ja' : 'Nee'; }
  $('instknop').addEventListener('click', function () {
    var s = state, c = caps; $('instregels').replaceChildren(); $('capregels').replaceChildren();
    if (s) {
      var b = $('instregels');
      b.appendChild(regel('Router', s.router.ok ? 'Verbonden' : (s.router.error || 'Niet bereikbaar'), s.router.ok ? 'ok' : 'fout'));
      if (s.peek.enabled) b.appendChild(regel('Peek', !s.peek.enabled ? 'Niet gekoppeld' : s.peek.ok ? 'Verbonden' : (s.peek.error || 'Niet bereikbaar'), s.peek.enabled && s.peek.ok ? 'ok' : (s.peek.enabled ? 'fout' : '')));
      b.appendChild(regel('Apparaten', s.totals.online + ' online, ' + s.totals.known + ' bekend'));
      b.appendChild(regel('Versie', s.version + (s.demo ? ' (demo)' : '')));
    }
    if (c) {
      var k = $('capregels');
      k.appendChild(regel('Router herstarten', ja(c.reboot), c.reboot ? 'ok' : 'mid'));
      k.appendChild(regel('Vaste IP\'s', ja(c.reserve), c.reserve ? 'ok' : 'mid'));
      k.appendChild(regel('Apparaten blokkeren', ja(c.block), c.block ? 'ok' : 'mid'));
      k.appendChild(regel('DNS wisselen', ja(c.dns), c.dns ? 'ok' : 'mid'));
      $('methoden').textContent = c.methods.length ? c.methods.join(', ') : 'Nog niet ingelogd op de router.';
    }
    fillNames(); fillProbe();
    $('inst').showModal();
  });
  $('instsluit').addEventListener('click', function () { $('inst').close(); });
  $('inst').addEventListener('click', function (e) { if (e.target === this) this.close(); });
  $('uitlog').addEventListener('click', function () {
    api('api/logout', { method: 'POST' }).then(function () { $('inst').close(); state = null; caps = null; showLogin(); });
  });

  api('api/me').then(function (r) { if (r.ok) showApp(); else showLogin(); }).catch(showLogin);
})();
