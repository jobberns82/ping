# Ping

Netwerkoverzicht en routerbediening voor thuis. Ping toont alle apparaten op je netwerk met live snelheid en verbruik per dag, beheert zelf namen, notities en iconen per apparaat (eenmalig over te nemen uit [Peek](https://github.com/jobberns82/peek)), en kan (als je router het ondersteunt) apparaten blokkeren, vaste IP's instellen, gast- en IoT-netwerk schakelen en wisselen tussen DNS van de provider en eigen DNS.

Gemaakt voor een TP-Link Archer BE230 in routermodus. De wifi regelen de Deco's in AP-modus; daar doet Ping niets mee.

## Installeren

Gebruik `deploy/docker-compose.yml`. Vul zelf de gebruikersnaam en wachtwoorden in. Zet daarna het package `ping` op GitHub op Public, zodat de image opgehaald kan worden.

| Variabele | Betekenis | Standaard |
| --- | --- | --- |
| `PING_USER`, `PING_PASSWORD` | inloggen op Ping (wachtwoord minimaal 8 tekens) | verplicht |
| `ROUTER_URL`, `ROUTER_PASSWORD` | adres en wachtwoord van de router | `http://192.168.0.1` |
| `ROUTER_USER` | gebruikersnaam van de router | `admin` |
| `PEEK_URL`, `PEEK_USER`, `PEEK_PASSWORD` | koppeling met Peek om namen over te nemen (optioneel) | uit |
| `PORT` | poort van de webinterface | 6002 |
| `PING_POLL` | seconden tussen metingen | 3 |
| `PING_SPEED_UNIT` | `bytes` of `bits`, eenheid van de routersnelheden | bytes |
| `DATA_DIR` | map voor opslag | `/data` |

## Hoe het werkt

- Namen: eigen keuze gaat voor Peek, Peek gaat voor de naam van de router. Fabrikant komt uit Peek, anders uit de IEEE-lijst die Ping zelf ophaalt (`/data/oui.json`).
- Eén sessie naar de router, elke 3 seconden een meting. De pagina praat alleen met Ping, nooit rechtstreeks met de router.
- Verbruik per dag wordt opgebouwd uit het verschil van de teller van de router bij elke meting, en 35 dagen bewaard in `/data/ping.json`.
- Een apparaat is nieuw als het na de eerste meting voor het eerst verschijnt en je het nog niet als bekend hebt gemarkeerd.
- Schrijven naar de router vraagt altijd eerst een bevestiging. Functies die de router niet ondersteunt worden niet getoond; Instellingen laat zien wat er wel kan.

## Beveiliging

Alles achter een login, foute pogingen worden afgeremd, sessiecookie is HttpOnly en SameSite, strikte Content-Security-Policy en namen uit het netwerk worden nooit als HTML getoond. Zet Ping achter https als je hem buiten je netwerk bereikbaar maakt.

## Ontwikkelen

```
python -m unittest discover -s tests
PING_DEMO=1 python -c "from ping.server import create_app; create_app().run(port=6002)"   # demo, gebruiker demo, wachtwoord demodemo
```

Zie `CLAUDE.md` voor de werkafspraken.
