import os
import os
import tempfile
import time
import unittest

os.environ.pop("DATA_DIR", None)

from ping import __version__
from ping.auth import Auth
from ping.config import Config
from ping.merge import build_devices
from ping.oui import Oui, clean, parse_csv, vendor_from_name
from ping.peek import PeekClient
from ping.poller import Poller
from ping.router import DemoSource, Unsupported
from ping.server import create_app
from ping.store import Store
from ping.tfa import STEP, Tfa, code_for
from ping.usage import Usage
from ping.util import guess_icon, is_private_mac, norm_mac


def demo_app():
    cfg = Config({"PING_DEMO": "1", "DATA_DIR": ""})
    app = create_app(cfg, start_poller=False)
    app.config["PING_POLLER"].tick()
    return app


def login(c):
    r = c.post("/api/login", json={"user": "demo", "password": "demodemo"})
    assert r.status_code == 200
    return c


class Util(unittest.TestCase):
    def test_norm_mac(self):
        self.assertEqual(norm_mac("5C-2F-AF-46-F4-72"), norm_mac("5c:2f:af:46:f4:72"))
        self.assertEqual(norm_mac(None), "")

    def test_private_mac(self):
        self.assertTrue(is_private_mac("B2-4B-80-53-08-7E"))
        self.assertFalse(is_private_mac("C8-FE-0F-FD-98-EB"))

    def test_icon_guess(self):
        self.assertEqual(guess_icon("HomePodKantoor"), "speaker")
        self.assertEqual(guess_icon("onbekend ding"), "unknown")


class OuiTests(unittest.TestCase):
    CSV = "Registry,Assignment,Organization Name,Organization Address\nMA-L,F434F0,\"Apple, Inc.\",Cupertino\nMA-L,C8FE0F,ASRock Incorporation,Taipei\n"

    def test_parse_and_clean(self):
        t = parse_csv(self.CSV)
        self.assertEqual(t["f434f0"], "Apple")
        self.assertEqual(clean("Acme Co., Ltd."), "Acme")

    def test_lookup_skips_private_macs(self):
        o = Oui(None)
        o.refresh(fetch=lambda: self.CSV)
        self.assertEqual(o.lookup("F4-34-F0-5D-D5-1D"), "Apple")
        self.assertEqual(o.lookup("b2:4b:80:53:08:7e"), "")
        self.assertEqual(o.status()["count"], 2)

    def test_refresh_failure_keeps_old_list(self):
        o = Oui(None)
        o.refresh(fetch=lambda: self.CSV)
        o.refresh(fetch=lambda: (_ for _ in ()).throw(OSError("geen netwerk")))
        self.assertEqual(o.lookup("f434f0000000"), "Apple")
        self.assertIn("geen netwerk", o.status()["error"])

    def test_name_guess(self):
        self.assertEqual(vendor_from_name("iPhone-van-Job"), "Apple")
        self.assertEqual(vendor_from_name("onbekend"), "")


class UsageTests(unittest.TestCase):
    def test_delta_and_reset(self):
        u = Usage({})
        now = time.time()
        u.add([("aa", 1000)], now)           # eerste meting telt niet mee
        u.add([("aa", 1600)], now)           # +600
        u.add([("aa", 200)], now)            # teller begon opnieuw: +200
        self.assertEqual(u.sum_days("aa", 1, now), 800)
        self.assertEqual(u.total_days(7), 800)

    def test_history_has_gaps_filled(self):
        u = Usage({})
        h = u.history("aa", 14, time.time())
        self.assertEqual(len(h), 14)
        self.assertTrue(all(x["bytes"] == 0 for x in h))


class MergeTests(unittest.TestCase):
    def test_peek_name_wins_and_offline_kept(self):
        store = Store(None)
        now = time.time()
        dev = [{"mac": "5C-2F-AF-46-F4-72", "ip": "192.168.2.34", "name": "HW-energysocket", "down_bps": 5, "up_bps": 1, "traffic": 10}]
        peek = {"5c2faf46f472": {"name": "Energiestekker", "icon": "plug", "vendor": "HomeWizard", "note": "", "privateMac": False}}
        out = build_devices(dev, peek, store, now)
        self.assertEqual(out[0]["name"], "Energiestekker")
        self.assertEqual(out[0]["icon"], "plug")
        out = build_devices([], peek, store, now + 5)
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["online"])
        self.assertEqual(out[0]["name"], "Energiestekker")

    def test_own_beats_peek_beats_router(self):
        store = Store(None)
        now = time.time()
        dev = [{"mac": "aa:bb:cc:dd:ee:01", "ip": "1.1.1.1", "name": "routernaam"}]
        peek = {"aabbccddee01": {"name": "Peeknaam", "icon": "tv", "note": "uit peek", "vendor": "Sony"}}
        self.assertEqual(build_devices(dev, peek, store, now)[0]["name"], "Peeknaam")
        store.set_own("aabbccddee01", "Eigen naam", "", "phone")
        d = build_devices(dev, peek, store, now)[0]
        self.assertEqual((d["name"], d["icon"], d["note"], d["vendor"]), ("Eigen naam", "phone", "uit peek", "Sony"))
        store.set_own("aabbccddee01", "", "", "")
        self.assertEqual(build_devices(dev, peek, store, now)[0]["name"], "Peeknaam")
        self.assertEqual(build_devices(dev, {}, store, now)[0]["name"], "routernaam")

    def test_vendor_from_own_list(self):
        o = Oui(None)
        o.refresh(fetch=lambda: OuiTests.CSV)
        d = build_devices([{"mac": "f4:34:f0:5d:d5:1d", "ip": "", "name": "x"}], {}, Store(None), time.time(), oui=o)[0]
        self.assertEqual(d["vendor"], "Apple")

    def test_fallback_to_router_name(self):
        out = build_devices([{"mac": "aa:bb:cc:dd:ee:ff", "ip": "1.1.1.1", "name": "iPhone"}], {}, Store(None), time.time())
        self.assertEqual(out[0]["name"], "iPhone")
        self.assertFalse(out[0]["in_peek"])

    def test_sorted_busy_first(self):
        dev = [{"mac": "00:00:00:00:00:01", "ip": "", "name": "stil", "down_bps": 0, "up_bps": 0},
               {"mac": "00:00:00:00:00:02", "ip": "", "name": "druk", "down_bps": 900, "up_bps": 1}]
        out = build_devices(dev, {}, Store(None), time.time())
        self.assertEqual(out[0]["name"], "druk")

    def test_no_new_before_first_success(self):
        store = Store(None)
        store.touch("aa", "1.1.1.1", "x", time.time())
        self.assertFalse(store.is_new("aa", time.time()))

    def test_new_device_logic(self):
        store = Store(None)
        now = time.time()
        store.data["baseline"] = now - 86400
        store.touch("aa", "1.1.1.1", "x", now - 600)
        self.assertTrue(store.is_new("aa", now))
        store.ack_new()
        self.assertFalse(store.is_new("aa", now))
        store.touch("bb", "1.1.1.2", "y", now - 100000)
        self.assertFalse(store.is_new("bb", now))


class AuthTests(unittest.TestCase):
    def test_token_and_throttle(self):
        a = Auth(None, "job", "geheimgeheim")
        self.assertTrue(a.check("job", "geheimgeheim"))
        self.assertFalse(a.check("job", "fout"))
        self.assertTrue(a.valid(a.token()))
        self.assertFalse(a.valid("rommel"))
        for _ in range(5):
            a.fail("1.2.3.4")
        self.assertGreater(a.blocked_for("1.2.3.4"), 0)
        a.ok("1.2.3.4")
        self.assertEqual(a.blocked_for("1.2.3.4"), 0)


class TfaTests(unittest.TestCase):
    PW = {"user": "demo", "password": "demodemo"}

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.app = demo_app()
        self.tfa = self.app.config["PING_TFA"]
        self.tfa.path = os.path.join(self.dir.name, "tfa.json")
        self.c = login(self.app.test_client())

    def enable(self):
        secret = self.c.post("/api/tfa/start", json={}).get_json()["secret"]
        self.code = code_for(secret, int(time.time() // STEP))
        r = self.c.post("/api/tfa/aan", json={"code": self.code})
        self.assertEqual(r.status_code, 200)
        self.herstel = r.get_json()["herstel"]
        self.assertEqual(len(self.herstel), 8)

    def try_login(self, c=None, **extra):
        return (c or self.app.test_client()).post("/api/login", json={**self.PW, **extra})

    def test_rfc_vector(self):
        self.assertEqual(code_for("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59 // 30), "287082")

    def test_needs_login(self):
        for p in ("start", "aan", "uit"):
            self.assertEqual(self.app.test_client().post("/api/tfa/" + p, json={}).status_code, 401)

    def test_wrong_code_does_not_enable(self):
        self.c.post("/api/tfa/start", json={})
        self.assertEqual(self.c.post("/api/tfa/aan", json={"code": "abc"}).status_code, 400)
        self.assertFalse(self.c.get("/api/me").get_json()["tfa"])

    def test_login_needs_code(self):
        self.enable()
        c = self.app.test_client()
        r = self.try_login(c)
        self.assertEqual((r.status_code, r.get_json()["need2fa"]), (401, True))
        self.assertEqual(c.get("/api/state").status_code, 401)
        self.assertNotIn("need2fa", c.post("/api/login", json={"user": "demo", "password": "fout"}).get_json())
        self.assertEqual(self.try_login(code=self.code).status_code, 401)   # al gebruikt bij het aanzetten
        self.assertEqual(self.try_login(code=self.herstel[0].upper()).status_code, 200)
        self.assertEqual(self.try_login(code=self.herstel[0]).status_code, 401)   # herstelcode werkt één keer

    def test_remember_device(self):
        self.enable()
        c = self.app.test_client()
        self.assertEqual(self.try_login(c, code=self.herstel[0], remember=True).status_code, 200)
        c.post("/api/logout")
        self.assertEqual(self.try_login(c).status_code, 200)
        c.set_cookie("ping_apparaat", "rommel")
        self.assertEqual(self.try_login(c).status_code, 401)

    def test_disable(self):
        self.enable()
        self.assertEqual(self.c.post("/api/tfa/uit", json={"password": "fout", "code": self.herstel[0]}).status_code, 403)
        self.assertEqual(self.c.post("/api/tfa/uit", json={"password": "demodemo", "code": "000"}).status_code, 403)
        self.assertEqual(self.c.post("/api/tfa/uit", json={"password": "demodemo", "code": self.herstel[0]}).status_code, 200)
        self.assertFalse(os.path.exists(self.tfa.path))
        self.assertEqual(self.try_login().status_code, 200)

    def test_too_many_wrong_codes(self):
        self.enable()
        for i in range(10):
            r = self.app.test_client().post("/api/login", json={**self.PW, "code": "x"}, headers={"X-Forwarded-For": f"10.0.0.{i}"})
            self.assertEqual(r.status_code, 401)
        self.assertEqual(self.try_login(code=self.herstel[0]).status_code, 429)

    def test_survives_restart_and_broken_file_stops(self):
        self.enable()
        self.assertTrue(Tfa(self.tfa.path).enabled)
        self.assertEqual(os.stat(self.tfa.path).st_mode & 0o777, 0o600)
        with open(self.tfa.path, "w") as f:
            f.write("{")
        with self.assertRaises(SystemExit):
            Tfa(self.tfa.path)


class PeekTests(unittest.TestCase):
    def test_disabled_without_url(self):
        p = PeekClient("", "", "")
        self.assertFalse(p.enabled)
        p.refresh()
        self.assertIsNone(p.ok)

    def test_error_keeps_old_names(self):
        p = PeekClient("http://127.0.0.1:1", "u", "p", timeout=0.3)
        p.names = {"aa": {"name": "x"}}
        p.refresh()
        self.assertFalse(p.ok)
        self.assertEqual(p.names, {"aa": {"name": "x"}})


class PollerTests(unittest.TestCase):
    def test_failure_is_reported_not_raised(self):
        class Boom:
            def fetch(self):
                raise RuntimeError("router weg")

            def close(self):
                pass
        p = Poller(Boom(), Store(None), PeekClient("", "", ""))
        p.tick()
        self.assertIn("router weg", p.view()["error"])


class ServerTests(unittest.TestCase):
    def test_login_required(self):
        c = demo_app().test_client()
        self.assertEqual(c.get("/api/state").status_code, 401)
        self.assertEqual(c.post("/api/block", json={"mac": "c8fe0ffd98eb", "blocked": True}).status_code, 401)
        self.assertEqual(c.get("/healthz").status_code, 200)

    def test_wrong_password(self):
        c = demo_app().test_client()
        self.assertEqual(c.post("/api/login", json={"user": "demo", "password": "nee"}).status_code, 401)

    def test_json_required_and_cross_site_blocked(self):
        c = login(demo_app().test_client())
        self.assertEqual(c.post("/api/block", data="x").status_code, 415)
        r = c.post("/api/block", json={"mac": "c8fe0ffd98eb", "blocked": True}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)

    def test_state_and_csp(self):
        c = login(demo_app().test_client())
        r = c.get("/api/state")
        j = r.get_json()
        self.assertEqual(j["version"], __version__)
        self.assertEqual(j["totals"]["known"], 12)
        self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
        self.assertIn("ZimaOS server", [d["name"] for d in j["devices"]])
        self.assertEqual(j["totals"]["new"], 1)

    def test_block_reserve(self):
        c = login(demo_app().test_client())
        self.assertIn(c.post("/api/toggle", json={"name": "guest", "enable": True}).status_code, (404, 405))   # wifi-schakelaars bestaan niet meer
        self.assertEqual(c.post("/api/block", json={"mac": "c8:fe:0f:fd:98:eb", "blocked": True}).status_code, 200)
        self.assertEqual(c.post("/api/block", json={"mac": "kapot", "blocked": True}).status_code, 400)
        self.assertIn(c.post("/api/dns", json={"mode": "provider"}).status_code, (404, 405))
        self.assertNotIn("dns_mode", c.get("/api/capabilities").get_json())
        self.assertIn(c.post("/api/reboot", json={"confirm": True}).status_code, (404, 405))
        self.assertEqual(c.post("/api/reserve", json={"mac": "c8fe0ffd98eb", "ip": "999"}).status_code, 400)
        self.assertEqual(c.post("/api/reserve", json={"mac": "c8fe0ffd98eb", "ip": "192.168.2.3"}).status_code, 200)

    def test_unsupported_is_501(self):
        app = demo_app()
        src = app.config["PING_SOURCE"]
        src.block = lambda *a: (_ for _ in ()).throw(Unsupported("nee"))
        c = login(app.test_client())
        self.assertEqual(c.post("/api/block", json={"mac": "c8fe0ffd98eb", "blocked": True}).status_code, 501)

    def test_edit_device(self):
        c = login(demo_app().test_client())
        mac = "c8fe0ffd98eb"
        self.assertEqual(c.post("/api/device/" + mac, json={"name": "Mijn server", "note": "kelder", "icon": "server"}).status_code, 200)
        d = [x for x in c.get("/api/state").get_json()["devices"] if x["mac"] == mac][0]
        self.assertEqual((d["name"], d["note"], d["own"]["name"]), ("Mijn server", "kelder", "Mijn server"))
        self.assertEqual(c.post("/api/device/" + mac, json={"name": "x" * 61}).status_code, 400)
        self.assertEqual(c.post("/api/device/" + mac, json={"icon": "bestaatniet"}).status_code, 400)
        self.assertEqual(c.post("/api/device/aabbccddeeff", json={"name": "x"}).status_code, 404)
        self.assertEqual(c.post("/api/device/" + mac, json={}).status_code, 200)
        d = [x for x in c.get("/api/state").get_json()["devices"] if x["mac"] == mac][0]
        self.assertEqual(d["own"], {})

    def test_forget_only_offline(self):
        app = demo_app()
        c = login(app.test_client())
        self.assertEqual(c.post("/api/forget", json={"mac": "c8fe0ffd98eb"}).status_code, 409)
        self.assertEqual(c.post("/api/forget", json={"mac": "kapot"}).status_code, 400)
        store = app.config["PING_STORE"]
        store.touch("aabbccddeeff", "1.1.1.1", "oud", time.time() - 99999)
        app.config["PING_POLLER"].tick()
        self.assertEqual(c.post("/api/forget", json={"mac": "aabbccddeeff"}).status_code, 200)
        app.config["PING_POLLER"].tick()
        self.assertNotIn("aabbccddeeff", [d["mac"] for d in c.get("/api/state").get_json()["devices"]])

    def test_logged_out_by_other_session_waits(self):
        app = demo_app()
        po = app.config["PING_POLLER"]
        calls = []
        real = po.source.fetch
        def kapot():
            calls.append(1)
            raise ValueError("sessie verlopen")
        po.source.fetch = kapot
        po.tick()
        self.assertGreater(po.hold_until, time.time() + 500)
        self.assertIn("ingelogd", po.view()["error"])
        po.hold_until = 0
        po.source.fetch = lambda: (_ for _ in ()).throw(ConnectionError("weg"))
        po.updated = time.time()
        po.tick()
        self.assertLess(po.hold_until, time.time())   # netwerkfout: geen lange wachttijd

    def test_disconnect_and_connect(self):
        app = demo_app()
        c = login(app.test_client())
        self.assertEqual(c.post("/api/connection", json={"connected": "ja"}).status_code, 400)
        self.assertEqual(c.post("/api/connection", json={"connected": False}).status_code, 200)
        self.assertGreater(c.get("/api/state").get_json()["hold_until"], time.time() + 1000)
        self.assertEqual(c.post("/api/connection", json={"connected": True}).status_code, 200)
        self.assertEqual(c.get("/api/state").get_json()["hold_until"], 0)

    def test_index_html_not_corrupted(self):
        import re
        h = open(os.path.join(os.path.dirname(__file__), "..", "ping", "static", "index.html")).read()
        h = re.sub(r"\?v=[0-9.]+", "", h)
        self.assertEqual(re.findall(r"\d\.\d\.\d", h), [])   # zo zie je kapotte padgegevens na een slordige vervanging

    def test_live_samples_and_fast_mode(self):
        app = demo_app()
        c = login(app.test_client())
        po = app.config["PING_POLLER"]
        mac = "c8fe0ffd98eb"
        self.assertEqual(c.get("/api/live/kapot").status_code, 404)
        for _ in range(3):
            po.tick()
        r = c.get("/api/live/" + mac).get_json()
        self.assertGreaterEqual(len(r["samples"]), 3)
        self.assertEqual(len(r["samples"][0]), 3)
        self.assertTrue(r["fast"])
        self.assertTrue(po.is_fast())
        po.fast_until = 0
        self.assertFalse(po.is_fast())

    def test_geen_deco_meer(self):
        c = login(demo_app().test_client())
        st = c.get("/api/state").get_json()
        self.assertNotIn("deco", st)
        self.assertTrue(all("conn" not in d for d in st["devices"]))
        self.assertIn(c.post("/api/probe-deco", json={}).status_code, (404, 405))
        self.assertIn(c.post("/api/probe-wan", json={}).status_code, (404, 405))

    def test_vast_ip_roept_bibliotheek_goed_aan(self):
        from ping.router import TplinkSource

        class Res:
            def __init__(self, mac): self.macaddress = mac

        class Fake:
            def __init__(self, bestaand): self.bestaand, self.calls = bestaand, []
            def get_ipv4_reservations(self): return self.bestaand
            def add_ipv4_reservation(self, macaddr, ipaddr, comment="", enable=True): self.calls.append(("add", macaddr, ipaddr))
            def delete_ipv4_reservation(self, macaddr): self.calls.append(("delete", macaddr))

        for bestaand, verwacht in [([], [("add", "AA-BB-CC-DD-EE-FF", "192.168.2.50")]),
                                   ([Res("AA-BB-CC-DD-EE-FF")], [("delete", "AA-BB-CC-DD-EE-FF"), ("add", "AA-BB-CC-DD-EE-FF", "192.168.2.50")])]:
            src = TplinkSource("http://x", "admin", "x")
            src.client = Fake(bestaand)
            src.reserve("aa:bb:cc:dd:ee:ff", "192.168.2.50")
            self.assertEqual(src.client.calls, verwacht)

    def test_import_from_peek(self):
        c = login(demo_app().test_client())
        r = c.post("/api/import-peek", json={}).get_json()
        self.assertGreater(r["imported"], 5)
        d = [x for x in c.get("/api/state").get_json()["devices"] if x["mac"] == "c8fe0ffd98eb"][0]
        self.assertEqual(d["own"]["name"], "ZimaOS server")
        self.assertEqual(c.post("/api/import-peek", json={}).get_json()["imported"], 0)   # tweede keer niets nieuws

    def test_export_and_history(self):
        c = login(demo_app().test_client())
        self.assertIn("naam,ip,mac", c.get("/api/export.csv").get_data(as_text=True))
        self.assertEqual(len(c.get("/api/device/c8fe0ffd98eb").get_json()["days"]), 14)

    def test_static_files_and_version_files(self):
        c = demo_app().test_client()
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(c.get("/ping.js").status_code, 200)
        root = os.path.dirname(os.path.dirname(__file__))
        self.assertEqual(open(os.path.join(root, "VERSION")).read().strip(), __version__)
        self.assertIn("ping.css?v=" + __version__, c.get("/").get_data(as_text=True))

    def test_config_problems(self):
        self.assertTrue(Config({"PING_USER": "a", "PING_PASSWORD": "kort"}).problems())
        self.assertFalse(Config({"PING_USER": "a", "PING_PASSWORD": "langgenoeg", "ROUTER_PASSWORD": "x"}).problems())


if __name__ == "__main__":
    unittest.main()
