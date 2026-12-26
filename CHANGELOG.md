# Wijzigingen

## 0.10.0 (2026-12-26)

- Tweestapsverificatie met een code uit een authenticator-app (bijvoorbeeld Wachtwoorden op de iPhone). Aan en uit te zetten bij Instellingen, met 8 herstelcodes die elk één keer werken.
- Inloggen vraagt na het wachtwoord om de code. Met "Onthoud dit apparaat" is die op dat apparaat 30 dagen niet nodig.
- Na 10 foute codes in een kwartier accepteert Ping een tijdje geen codes meer.
- Geen telefoon en geen herstelcodes meer: verwijder `tfa.json` uit de datamap en herstart de container.

## 0.9.5 (2026-12-17)

- Vast IP maken werkt weer: Ping riep de bibliotheek verkeerd aan (de melding "missing 1 required positional argument: 'ipaddr'"). Nu met MAC en IP apart, zoals de bibliotheek het verwacht. Bestaat er al een reservering voor het apparaat, dan wordt die eerst verwijderd en daarna opnieuw toegevoegd.

## 0.9.4 (2026-12-11)

- Loginscherm: logo en naam naast elkaar in het venster, versienummer en Auto/licht/donker-schakelaar eronder. Dag en nacht heeft nu ook een Auto-stand die het apparaat volgt.

## 0.9.3 (2026-12-07)

- De kop heeft dezelfde verhoudingen als Disks: logo 34 px, titel 1,4 rem en zwaarder, ronde knoppen van 40 px zonder rand, 28 px ruimte bovenaan.
- Favicon en logo zonder achtergrond. Het beeldmerk staat ook als SVG en als PNG van 2048 px in de map logo.

## 0.9.2 (2026-12-07)

- Router herstarten is eruit, en daarmee de hele rechterkolom. De lijst gebruikt nu de volle breedte.
- Ping is smaller (1180 px in plaats van 1760 px) en de snelheidskolom rechts in de rij is maximaal 300 px breed.

## 0.9.1 (2026-12-07)

- De DNS-schakelaar (Eigen/Provider) is uit Ping gehaald, met alles wat erbij hoorde. Ping schrijft de DNS-instelling van de router niet meer.

## 0.9.0 (2026-12-07)

- De Deco is helemaal weg uit Ping (geen koppeling, geen uitleesknop, geen verbindingstype per apparaat, geen DECO-variabelen).
- Het routerpaneel met internettoegang, processor en geheugen is weg, net als de lijst met routerfuncties, de routeropdrachten en de uitleesknop voor de router-DNS.
- De knop Loskoppelen/Verbinden staat nu in Instellingen, bij de regel Router.

## 0.8.1 (2026-12-07)

- Het verbruik per apparaat is uit het overzicht en het detailvenster gehaald (kolom, Dag/Week/Maand en de grafiek van 14 dagen). Het totaal bovenaan blijft. De gegevens worden op de achtergrond nog bewaard.

## 0.8.0 (2026-12-07)

- Live grafiek van de laatste minuut in het detailvenster van een apparaat, met download en upload. Zolang het venster openstaat vraagt Ping de router zo snel als hij aankan (maximaal elke halve seconde); daarna meet hij weer elke 3 seconden. Hooguit 10 minuten achter elkaar snel. Bovenin staat de werkelijke meetsnelheid.

## 0.7.0 (2026-12-07)

- De wifi-schakelaars (gast en IoT) van de router zijn verwijderd, samen met de opdracht erachter. Ping doet niets meer met wifi-instellingen. Herstarten, DNS, blokkeren en vaste IP's blijven.
- Router-paneel: Internet toegang: Ja of Nee.
- Deco uitlezen toont nu ook de ruwe gegevens per node en per apparaat (alleen lezen), als voorbereiding op per apparaat: wifi of kabel en op welke Deco.

## 0.6.2 (2026-12-07)

- De Deco's in het Router-paneel tonen per Deco of hij internet heeft: Internet (groen), Geen internet of Niet verbonden (rood).

## 0.6.1 (2026-12-07)

- Ping gebruikt nu veel meer van de breedte van het scherm (tot 1760 px, was 1240 px), met een iets bredere zijkolom.

## 0.6.0 (2026-12-07)

- Het IP-adres staat nu per apparaat in een eigen kolom in het overzicht (op de telefoon rechts naast de naam).
- Sorteren op Naam of IP, oplopend en aflopend: tik nogmaals op dezelfde knop om om te draaien. IP-adressen worden echt op nummer gesorteerd (.3 voor .28). Druk is de oude volgorde. De keuze wordt onthouden.

## 0.5.1 (2026-12-07)

- Router-paneel toont bij de Deco's geen dBm meer: bij Deco's die met kabel verbonden zijn zegt die waarde niets. Alleen Hoofd, Verbonden of Niet verbonden.

## 0.5.0 (2026-12-07)

- Verbinding per apparaat uit de Deco's: Kabel, Wifi 2,4/5/6 GHz, IoT of Gast. Ping leest dit elke 30 seconden (alleen lezen) en toont het in de lijst en bij Verbinding in het detailvenster.
- Router-paneel toont de Deco's met de verbinding tussen de Deco's (dBm). Onder -70 geel, onder -80 rood.
- Hersteld: zeven iconen (tandwiel, airco, ventilator, hub, laadpaal, vraagteken, zon) en de grafiek van 14 dagen waren sinds 0.2.0 beschadigd door een slordige versie-vervanging. Een test bewaakt dit nu.
- Vereist DECO_URL en DECO_PASSWORD. Zonder die twee verandert er niets.

## 0.4.2 (2026-12-07)

- Deco uitlezen toont het verbindingstype leesbaar en meer velden per apparaat.

## 0.4.1 (2026-12-07)

- Deco uitlezen: het zelf ondertekende certificaat van de Deco wordt voor deze lokale verbinding geaccepteerd (SSLError opgelost).

## 0.4.0 (2026-12-07)

- Optionele alleen-lezen koppeling met de Deco's (DECO_URL, DECO_PASSWORD) en in Instellingen een knop Deco uitlezen. Eerste proef om te zien of de Deco's in AP-modus wifi of bedraad, band en signaal melden. Er wordt niets aan de wifi gewijzigd.

## 0.3.1 (2026-12-07)

- De melding "Peek is niet gekoppeld" is weg, en Peek staat alleen in Instellingen als hij is gekoppeld. Ping werkt zelfstandig.

## 0.3.0 (2026-12-07)

- DNS-schakelaar voor de BE230: Eigen (vaste DNS, bijvoorbeeld AdGuard) of Provider (DNS automatisch). Het eigen adres blijft in de router bewaard. Ping leest na het schrijven terug en zet de oude instelling terug als de router de wijziging niet overneemt. Werkt alleen als de router het internet via DHCP krijgt.

## 0.2.5 (2026-12-07)

- Instellingen: knop Router-DNS uitlezen. Alleen lezen: toont wat de router antwoordt over zijn internetinstellingen, als voorbereiding op de DNS-schakelaar. Wachtwoorden worden niet getoond.

## 0.2.4 (2026-12-07)

- Wordt Ping geweigerd terwijl hij net nog werkte (omdat jij zelf op de router bent ingelogd), dan wacht hij 10 minuten voordat hij opnieuw inlogt. Zo word je niet meer uitgelogd zolang je in de routerpagina werkt. Bij een gewone verbindingsfout probeert hij snel opnieuw. In het Router-paneel staat een knop Loskoppelen (uitloggen en 30 minuten niet meten) of Verbinden (meteen weer verder).

## 0.2.1 (2026-12-07)

- Bevestigingsknop bij Blokkeren, Herstarten en Vergeten was onleesbaar (rode tekst op rood): wit gemaakt.

## 0.2.0 (2026-12-06)

Ping beheert nu zelf namen, notities en iconen, zodat Peek niet meer nodig is.

- Apparaten aanpassen: eigen naam, notitie en icoon (29 iconen). Leeg laten betekent terug naar de standaard. Volgorde: eigen keuze, dan Peek, dan de naam van de router.
- Namen, notities en zelf gekozen iconen eenmalig overnemen uit Peek (Instellingen). Peek blijft een optionele bron.
- Eigen fabrikantenlijst (IEEE, maandelijks bijgewerkt in de achtergrond) met raden op naam als terugval. Privé-adressen worden herkend.
- Offline apparaten kunnen worden vergeten.
- Vaste IP's (`add/update_ipv4_reservation`) en blokkeren (`block_device`) worden nu herkend op de BE230. Eerste echte test op de router nog nodig.
- Peek is volledig optioneel: zonder PEEK_URL werkt alles.
- Wijzigingen zijn meteen zichtbaar, zonder op de volgende meting te wachten.

## 0.1.0 (2026-12-06)

Eerste versie, opvolger van de Route-test.

- Live apparatenlijst met snelheid per apparaat en totalen, via de TP-Link Archer BE230.
- Namen, notities, iconen en fabrikant komen uit Peek; zonder Peek valt Ping terug op de naam van de router.
- Verbruik per dag, week en maand per apparaat, en een grafiek van 14 dagen in het detailvenster.
- Nieuwe apparaten worden gemeld en kunnen met één knop als bekend worden gemarkeerd.
- Schakelaars voor gast- en IoT-netwerk, router herstarten, vaste IP's, apparaten blokkeren en wisselen tussen DNS van de provider en eigen DNS. Alleen zichtbaar als de router het ondersteunt; Instellingen laat zien wat jouw router kan.
- Inloggen met ondertekende sessiecookie, afremmen van foute pogingen, strikte Content-Security-Policy.
- Licht en donker, telefoon en computer, CSV-export, demo-modus met verzonnen apparaten.
