# Ping: werkafspraken

- Eigenaar: Job. Altijd Nederlands. Rustig, één kleine genummerde stap tegelijk bij handelingen op de server; wacht op "done"/"check".
- Job werkt zelf niet in deze repository: Claude doet alle wijzigingen, commits en versies.
- Nooit wachtwoorden, tokens of gebruikersdata in de repository. In `deploy/docker-compose.yml` staan alleen voorbeeldwaarden.
- Zichtbare wijzigingen eerst met een screenshot laten zien (licht en donker, computer en telefoon). Uitlijning en consistentie zijn belangrijk voor Job.

## Wat het is

Opvolger van Route. Netwerkoverzicht en routerbediening voor het thuisnetwerk (TP-Link Archer BE230 in routermodus; de Deco's in AP-modus komen niet in Ping voor). Toont apparaten met live snelheid en verbruik per dag, beheert namen, notities en iconen zelf (import uit Peek mogelijk), en kan (als de router het ondersteunt) vaste IP's, blokkeren (geen herstart, geen DNS-schakelaar, geen routerinformatie). Indigoblauw, upload oranje. Logo: radar met groene stip.

## Harde regels

- Geen Deco en geen router-informatie in Ping: Ping is een soort Peek die ook de bandbreedte ziet. Ping praat niet met de Deco's en doet niets met wifi-instellingen. Geen routerpaneel met status, CPU of geheugen.
- Elke schrijfactie naar de router (vast IP, blokkeren) vraagt eerst een bevestiging in de interface. Server-routes voor schrijven vragen login en JSON.
- Schrijf-functies worden alleen getoond als `/api/capabilities` ze meldt. Nooit een knop tonen die niet kan werken.
- Alles wat uit het netwerk komt (apparaatnamen) is onbetrouwbaar: alleen met `textContent` tonen, nooit als HTML. CSP staat geen inline script of stijl toe. Geen `style=` attributen in HTML; wel `element.style` via JavaScript.
- Eén worker en één sessie naar de router (de poller). Routeropdrachten lopen onder `TplinkSource.lock`.
- Alle API-routes achter de login, behalve `/api/login`, `/api/logout`, `/api/version`, `/healthz`.
- Ping beheert namen, notities en iconen zelf (`own` in `ping.json`). Volgorde: eigen keuze, Peek, router. Peek wordt alleen gelezen (bron en eenmalige import), nooit beschreven.
- Snelheden van de router zijn waarschijnlijk bytes per seconde (`PING_SPEED_UNIT`). Controleren tegen de routerinterface.


## Structuur

- `ping/server.py`: Flask-app en API. `ping/router.py`: router (TplinkSource) en demo (DemoSource). `ping/poller.py`: pollt elke 3 s. `ping/peek.py`: namen uit Peek. `ping/oui.py`: fabrikantenlijst. `ping/merge.py`: samenvoegen. `ping/usage.py`: verbruik per dag. `ping/store.py`: JSON-opslag. `ping/auth.py`: login. `ping/tfa.py`: tweestapsverificatie (zelfde module als Gate; `tfa.json` in de datamap).
- `ping/static/`: `index.html`, `ping.css`, `ping.js`, `theme.js`, `tweestaps.js` (venster, gelijk aan Medit), `qr.js` (gelijk aan Gate), iconen en logo.
- `tests/test_ping.py`: tests (`python -m unittest discover -s tests`).
- `deploy/docker-compose.yml`, `Dockerfile`, `VERSION`.

## Image en versies

- GitHub Actions test, bouwt en publiceert naar `ghcr.io/jobberns82/ping` (`latest` en versie) bij elke push naar main. Het package moet één keer op Public gezet worden.
- Na elke wijziging: versie ophogen in `VERSION` en `ping/__init__.py` en de `?v=` in `index.html`; sectie `## X.Y.Z (datum)` bovenaan CHANGELOG.md; testen; commit en push.
- Poort 6002 (niet 6000: browsers blokkeren die).

## Demo en screenshots

`PING_DEMO=1 PORT=6002 python -c "from ping.server import create_app; create_app().run(port=6002)"` met verzonnen apparaten en alle functies in het geheugen (gebruiker `demo`, wachtwoord `demodemo`). Daarna foto's met Chrome/Playwright in licht en donker, computer en telefoon.
