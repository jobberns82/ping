import os

from flask import Flask, jsonify, make_response, request, send_from_directory

from . import __version__
from .auth import COOKIE, SESSION_SECONDS, Auth
from .config import Config
from .deco import DecoProbe, DecoSource, DemoDeco
from .oui import Oui
from .peek import PeekClient
from .poller import Poller
from .router import DEMO_PEEK, DemoSource, TplinkSource, Unsupported
from .util import VALID_ICONS, norm_mac
import csv
import threading
import io
import re
import time
from .store import Store

STATIC = os.path.join(os.path.dirname(__file__), "static")
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def create_app(config=None, start_poller=True):
    cfg = config or Config()
    problems = cfg.problems()
    if problems:
        raise SystemExit("Ping start niet: " + "; ".join(problems))

    app = Flask(__name__, static_folder=None)
    store = Store(None if cfg.demo and not os.environ.get("DATA_DIR") else cfg.data_dir)
    auth = Auth(None if cfg.demo and not os.environ.get("DATA_DIR") else cfg.data_dir, cfg.user, cfg.password)
    deco = DecoProbe(cfg.deco_url, cfg.deco_user, cfg.deco_password)
    peek = PeekClient(cfg.peek_url, cfg.peek_user, cfg.peek_password)
    if cfg.demo:
        source = DemoSource()
        peek.names = {k: dict(v) for k, v in DEMO_PEEK.items()}
        peek.ok, peek.url = True, ""
    else:
        source = TplinkSource(cfg.router_url, cfg.router_user, cfg.router_password, cfg.speed_unit)
    decosrc = DemoDeco() if cfg.demo else DecoSource(deco)
    oui = Oui(None if cfg.demo and not os.environ.get("DATA_DIR") else cfg.data_dir)
    poller = Poller(source, store, peek, cfg.poll_seconds, cfg.peek_refresh, oui=oui, deco=decosrc)
    if cfg.demo:
        _seed_demo(poller, store)
    app.config.update(PING_SOURCE=source, PING_OUI=oui, PING_CFG=cfg, PING_AUTH=auth, PING_POLLER=poller, PING_PEEK=peek, PING_STORE=store)
    if start_poller:
        poller.start()
        decosrc.start()
        if not cfg.demo:
            oui.start()

    def client_ip():
        return request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()

    def secure():
        return request.is_secure or request.headers.get("X-Forwarded-Proto") == "https"

    def logged_in():
        return auth.valid(request.cookies.get(COOKIE))

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.before_request
    def guard():
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("Sec-Fetch-Site") == "cross-site":
                return jsonify(error="Niet toegestaan"), 403
            if request.path != "/api/logout" and not (request.content_type or "").startswith("application/json"):
                return jsonify(error="JSON verwacht"), 415

    @app.get("/healthz")
    def healthz():
        return "ok", 200, {"Content-Type": "text/plain"}

    @app.get("/api/version")
    def version():
        return jsonify(version=__version__)

    @app.post("/api/login")
    def login():
        ip = client_ip()
        wait = auth.blocked_for(ip)
        if wait:
            return jsonify(error=f"Te veel pogingen, probeer het over {wait} seconden opnieuw"), 429, {"Retry-After": str(wait)}
        b = request.get_json(silent=True) or {}
        if auth.check(str(b.get("user", "")), str(b.get("password", ""))):
            auth.ok(ip)
            resp = make_response(jsonify(ok=True))
            resp.set_cookie(COOKIE, auth.token(), max_age=SESSION_SECONDS, httponly=True, samesite="Lax", secure=secure())
            return resp
        auth.fail(ip)
        return jsonify(error="Gebruikersnaam of wachtwoord klopt niet"), 401

    @app.post("/api/logout")
    def logout():
        resp = make_response(jsonify(ok=True))
        resp.delete_cookie(COOKIE)
        return resp

    @app.get("/api/me")
    def me():
        if not logged_in():
            return jsonify(error="Niet ingelogd"), 401
        return jsonify(user=cfg.user)

    @app.get("/api/state")
    def state():
        if not logged_in():
            return jsonify(error="Niet ingelogd"), 401
        v = poller.view()
        devs = v["devices"]
        online = [d for d in devs if d["online"]]
        info = v["info"]
        return jsonify(
            version=__version__, demo=cfg.demo, updated=v["updated"], interval=cfg.poll_seconds, hold_until=poller.hold_until if poller.hold_until > time.time() else 0,
            router={"ok": not v["error"] and bool(v["updated"]), "error": v["error"], **info},
            deco=decosrc.view() | {"conn": {}},
            peek={"enabled": bool(peek.enabled or cfg.demo), "ok": peek.ok, "error": peek.error, "url": cfg.peek_url},
            totals={"down_bps": sum(d["down_bps"] for d in online), "up_bps": sum(d["up_bps"] for d in online),
                    "online": len(online), "known": len(devs), "new": sum(1 for d in devs if d["new"]),
                    "today": poller.usage.total_days(1), "week": poller.usage.total_days(7), "month": poller.usage.total_days(30)},
            oui=oui.status(), history=v["history"], devices=devs,
        )

    def need_login():
        return None if logged_in() else (jsonify(error="Niet ingelogd"), 401)

    def run(fn, *a):
        """Voert een routeropdracht uit en vertaalt fouten naar leesbare meldingen."""
        try:
            fn(*a)
            return jsonify(ok=True)
        except Unsupported as e:
            return jsonify(error=str(e)), 501
        except Exception as e:
            return jsonify(error=f"{type(e).__name__}: {e}"[:200]), 502

    @app.get("/api/capabilities")
    def capabilities():
        return need_login() or jsonify(**source.caps(), dns_mode=_dns_mode())

    def _dns_mode():
        try:
            return source.get_dns()
        except Exception:
            return None

    @app.post("/api/toggle")
    def toggle():
        bad = need_login()
        if bad:
            return bad
        b = request.get_json(silent=True) or {}
        if b.get("name") not in ("guest", "iot") or not isinstance(b.get("enable"), bool):
            return jsonify(error="Ongeldige opdracht"), 400
        return run(source.set_toggle, b["name"], b["enable"])

    @app.post("/api/reboot")
    def reboot():
        bad = need_login()
        if bad:
            return bad
        if (request.get_json(silent=True) or {}).get("confirm") is not True:
            return jsonify(error="Bevestiging ontbreekt"), 400
        return run(source.reboot)

    @app.post("/api/reserve")
    def reserve():
        bad = need_login()
        if bad:
            return bad
        b = request.get_json(silent=True) or {}
        mac, ip = norm_mac(b.get("mac")), str(b.get("ip", ""))
        if len(mac) != 12 or not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
            return jsonify(error="Ongeldig MAC-adres of IP"), 400
        return run(source.reserve, ":".join(mac[i:i + 2] for i in range(0, 12, 2)), ip)

    @app.post("/api/block")
    def block():
        bad = need_login()
        if bad:
            return bad
        b = request.get_json(silent=True) or {}
        mac = norm_mac(b.get("mac"))
        if len(mac) != 12 or not isinstance(b.get("blocked"), bool):
            return jsonify(error="Ongeldige opdracht"), 400
        return run(source.block, ":".join(mac[i:i + 2] for i in range(0, 12, 2)), b["blocked"])

    @app.post("/api/dns")
    def dns():
        bad = need_login()
        if bad:
            return bad
        mode = (request.get_json(silent=True) or {}).get("mode")
        if mode not in ("provider", "eigen"):
            return jsonify(error="Ongeldige stand"), 400
        return run(source.set_dns, mode)

    @app.post("/api/probe-wan")
    def probe_wan():
        """Alleen lezen: laat zien wat de router over zijn internetinstellingen antwoordt."""
        bad = need_login()
        if bad:
            return bad
        if not hasattr(source, "probe_wan"):
            return jsonify(error="Alleen op de echte router"), 501
        try:
            data = source.probe_wan()
        except Unsupported as e:
            return jsonify(error=str(e)), 501
        except Exception as e:
            return jsonify(error=f"{type(e).__name__}: {e}"[:200]), 502
        # wachtwoorden en sessiegegevens nooit tonen
        def schoon(x):
            if isinstance(x, dict):
                return {k: ("***" if any(w in str(k).lower() for w in ("pass", "pwd", "secret", "token", "stok", "key")) else schoon(v)) for k, v in x.items()}
            if isinstance(x, list):
                return [schoon(v) for v in x]
            return x
        return jsonify(ok=True, result=schoon(data))

    @app.post("/api/probe-deco")
    def probe_deco():
        bad = need_login()
        if bad:
            return bad
        if not deco.enabled:
            return jsonify(error="DECO_URL en DECO_PASSWORD zijn niet ingesteld"), 501
        try:
            return jsonify(ok=True, result=deco.probe())
        except Exception as e:
            return jsonify(error=f"{type(e).__name__}: {e}"[:200]), 502

    @app.post("/api/connection")
    def connection():
        """Loskoppelen: uitloggen bij de router en 30 minuten niet meten. Verbinden: meteen weer verder."""
        bad = need_login()
        if bad:
            return bad
        b = request.get_json(silent=True) or {}
        if not isinstance(b.get("connected"), bool):
            return jsonify(error="connected (true of false) verwacht"), 400
        if b["connected"]:
            poller.hold_until = 0.0
        else:
            poller.hold_until = time.time() + 1800
            poller.was_held = False
            try:
                source.close()
            except Exception:
                pass
        return jsonify(ok=True)

    @app.post("/api/ack-new")
    def ack_new():
        bad = need_login()
        if bad:
            return bad
        store.ack_new()
        return jsonify(ok=True)

    @app.get("/api/device/<mac>")
    def device(mac):
        bad = need_login()
        if bad:
            return bad
        m = norm_mac(mac)
        return jsonify(mac=m, days=poller.usage.history(m, 14, time.time()))

    def valid_mac():
        b = request.get_json(silent=True) or {}
        m = norm_mac(b.get("mac"))
        return b, (m if len(m) == 12 else None)

    @app.post("/api/device/<mac>")
    def edit_device(mac):
        """Eigen naam, notitie en icoon. Lege velden zetten het terug naar de standaard."""
        bad = need_login()
        if bad:
            return bad
        b = request.get_json(silent=True) or {}
        m = norm_mac(mac)
        name, note, icon = str(b.get("name") or "").strip(), str(b.get("note") or "").strip(), str(b.get("icon") or "")
        if len(name) > 60 or len(note) > 120 or (icon and icon not in VALID_ICONS):
            return jsonify(error="Ongeldige invoer (naam maximaal 60, notitie maximaal 120 tekens)"), 400
        if not store.set_own(m, name, note, icon):
            return jsonify(error="Apparaat onbekend"), 404
        store.save(force=True)
        poller.rebuild()
        return jsonify(ok=True)

    @app.post("/api/forget")
    def forget():
        bad = need_login()
        if bad:
            return bad
        b, m = valid_mac()
        if not m:
            return jsonify(error="Ongeldig MAC-adres"), 400
        if any(d["mac"] == m and d["online"] for d in poller.view()["devices"]):
            return jsonify(error="Een apparaat dat online is kan niet worden vergeten"), 409
        store.forget(m)
        store.save(force=True)
        poller.rebuild()
        return jsonify(ok=True)

    @app.post("/api/import-peek")
    def import_peek():
        """Neemt eigen namen, notities en zelf gekozen iconen over uit Peek. Bestaande eigen keuzes blijven staan."""
        bad = need_login()
        if bad:
            return bad
        if not (peek.enabled or cfg.demo):
            return jsonify(error="Peek is niet gekoppeld"), 400
        if peek.enabled:
            peek.refresh()
            if not peek.ok:
                return jsonify(error=peek.error or "Peek niet bereikbaar"), 502
        done = 0
        for mac, p in peek.names.items():
            own = store.own(mac)
            name = own.get("name") or (p.get("customName") or "").strip()[:60]
            note = own.get("note") or (p.get("note") or "").strip()[:120]
            icon = own.get("icon") or (p.get("icon") if p.get("iconCustom") and p.get("icon") in VALID_ICONS else "")
            if (name, note, icon) != (own.get("name", ""), own.get("note", ""), own.get("icon", "")) and store.set_own(mac, name, note, icon):
                done += 1
        store.save(force=True)
        poller.rebuild()
        return jsonify(ok=True, imported=done)

    @app.post("/api/oui/update")
    def oui_update():
        bad = need_login()
        if bad:
            return bad
        if not oui.busy:
            threading.Thread(target=oui.refresh, daemon=True).start()
        return jsonify(ok=True), 202

    @app.get("/api/export.csv")
    def export():
        bad = need_login()
        if bad:
            return bad
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["naam", "ip", "mac", "fabrikant", "online", "vandaag_bytes", "week_bytes", "maand_bytes"])
        for d in poller.view()["devices"]:
            w.writerow([d["name"], d["ip"], d["mac"], d["vendor"], "ja" if d["online"] else "nee", d["today"], d["week"], d["month"]])
        return out.getvalue(), 200, {"Content-Type": "text/csv; charset=utf-8", "Content-Disposition": 'attachment; filename="ping-apparaten.csv"'}

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/<path:name>")
    def static_file(name):
        resp = send_from_directory(STATIC, name)
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    return app


def _seed_demo(poller, store):
    """Verzonnen geschiedenis en één nieuw apparaat, zodat de demo er vol uitziet."""
    import random
    from .router import DemoSource
    from .usage import day_key
    now = time.time()
    rnd = random.Random(7)
    for i in range(1, 14):
        day = poller.usage.d["days"].setdefault(day_key(now - i * 86400), {})
        for mac, _ip, _n, up, down in DemoSource.DEVICES:
            m = mac.replace(":", "")
            day[m] = int((up + down) * rnd.uniform(5, 60) * 86400 / 200)
    store.data["baseline"] = now - 3 * 86400
    for mac, ip, name, _u, _d in DemoSource.DEVICES:
        store.data["devices"][mac.replace(":", "")] = {"first": now - 9 * 86400, "last": now, "ip": ip, "name": name}
    store.data["devices"]["200484185b55"] = {"first": now - 3600, "last": now, "ip": "192.168.2.240", "name": "iPad van Job"}
