'use strict';
/* Venster om tweestapsverificatie aan of uit te zetten. De pagina geeft de serververzoeken en de eigen stijlnamen mee. */
window.tweestaps = function ({ start, aan, uit, klas = {} }) {
  const el = (tag, klasse, ...kinderen) => { const n = document.createElement(tag); if (klasse) n.className = klasse; n.append(...kinderen); return n; };
  const veld = (tekst, extra) => { const i = Object.assign(el('input', klas.veld), extra); return { i, l: el('label', 'tfa-veld', tekst, i) }; };
  // open(true) = staat aan, dus uitzetten; de belofte is klaar als het venster dicht is
  return function open(staatAan) {
    return new Promise((klaar, mis) => {
      const titel = el('h3', 'tfa-titel'), inhoud = el('div'), fout = el('p', 'tfa-fout');
      const nee = el('button', klas.nee, 'Annuleren'), ja = el('button', klas.ja);
      const form = el('form', '', titel, inhoud, fout, el('div', 'tfa-knoppen', nee, ja));
      const dlg = el('dialog', 'tfa-dlg', form);
      let vast = false;
      fout.setAttribute('role', 'alert'); nee.type = 'button'; ja.type = 'submit'; form.autocomplete = 'off';
      const toon = (t, knop, delen, verstuur) => {
        titel.textContent = t; ja.textContent = knop; fout.textContent = ''; inhoud.replaceChildren(...delen);
        form.onsubmit = async e => {
          e.preventDefault(); fout.textContent = ''; ja.disabled = true;
          try { await verstuur(); } catch (err) { fout.textContent = err.message; }
          ja.disabled = false;
        };
        if (!dlg.open) dlg.showModal();
        const i = inhoud.querySelector('input'); if (i) i.focus();
      };
      const uitleg = t => el('p', 'tfa-uitleg', t);
      nee.onclick = () => dlg.close();
      dlg.addEventListener('cancel', e => { if (vast) e.preventDefault(); });   // herstelcodes niet per ongeluk wegklikken
      dlg.addEventListener('close', () => { if (vast) return dlg.showModal(); dlg.remove(); klaar(); });
      const codeVeld = { inputMode: 'numeric', autocomplete: 'one-time-code', placeholder: '123456', required: true };
      const herstel = codes => {
        vast = true; nee.hidden = true;
        toon('Bewaar je herstelcodes', 'Klaar', [
          uitleg('Heb je je telefoon niet bij de hand, dan log je met een van deze codes in. Elke code werkt één keer. Bewaar ze ergens veilig.'),
          el('div', 'tfa-herstel', ...codes.map(c => el('span', '', c)))], async () => { vast = false; dlg.close(); });
      };
      document.body.append(dlg);
      if (staatAan) {
        const w = veld('Wachtwoord', { type: 'password', autocomplete: 'current-password', required: true });
        const c = veld('Code of herstelcode', { type: 'text', autocomplete: 'one-time-code', autocapitalize: 'none', spellcheck: false, required: true });
        toon('Tweestapsverificatie uitzetten', 'Uitzetten', [w.l, c.l], async () => { await uit(w.i.value, c.i.value); dlg.close(); });
        return;
      }
      start().then(r => {
        const svg = new DOMParser().parseFromString(r.qr, 'image/svg+xml').documentElement;
        const c = veld('Code uit de app', { type: 'text', ...codeVeld });
        toon('Tweestapsverificatie aanzetten', 'Aanzetten', [
          uitleg('Scan de QR-code met je telefoon en voeg hem toe aan Wachtwoorden of een andere authenticator-app. Vul daarna de 6 cijfers in.'),
          el('div', 'tfa-qr', document.importNode(svg, true)), el('p', 'tfa-sleutel', r.secret), c.l],
          async () => herstel((await aan(c.i.value)).herstel));
      }).catch(e => { dlg.remove(); mis(e); });
    });
  };
};
