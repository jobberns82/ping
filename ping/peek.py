"""Haalt namen, notities, iconen en fabrikant uit Peek. Peek blijft de plek waar namen worden beheerd."""
import time

import requests

from .util import norm_mac

KEEP = ("name", "customName", "note", "icon", "iconCustom", "vendor", "privateMac")


class PeekClient:
    def __init__(self, url, user, password, timeout=5):
        self.url, self.user, self.password, self.timeout = url, user, password, timeout
        self.session = requests.Session()
        self.logged_in = False
        self.names = {}
        self.ok = None
        self.error = ""
        self.updated = 0.0

    @property
    def enabled(self):
        return bool(self.url and self.user and self.password)

    def _login(self):
        r = self.session.post(self.url + "/api/login", json={"user": self.user, "password": self.password}, timeout=self.timeout)
        if r.status_code == 401:
            raise RuntimeError("Peek: gebruikersnaam of wachtwoord klopt niet")
        r.raise_for_status()
        self.logged_in = True

    def refresh(self):
        if not self.enabled:
            return
        try:
            if not self.logged_in:
                self._login()
            r = self.session.get(self.url + "/api/state", timeout=self.timeout)
            if r.status_code == 401:
                self._login()
                r = self.session.get(self.url + "/api/state", timeout=self.timeout)
            r.raise_for_status()
            names = {}
            for d in r.json().get("devices", []):
                mac = norm_mac(d.get("mac"))
                if mac:
                    names[mac] = {k: d.get(k) for k in KEEP}
            self.names, self.ok, self.error, self.updated = names, True, "", time.time()
        except Exception as e:  # netwerk, json, login: oude namen blijven staan
            self.logged_in = False
            self.ok, self.error = False, f"{type(e).__name__}: {e}"[:160]
