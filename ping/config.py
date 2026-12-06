"""Instellingen uit omgevingsvariabelen. Geen wachtwoorden in de code."""
import os


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Config:
    def __init__(self, env=None):
        e = env if env is not None else os.environ
        g = e.get
        self.user = g("PING_USER", "")
        self.password = g("PING_PASSWORD", "")
        self.port = int(g("PORT", "6002"))
        self.data_dir = g("DATA_DIR", "/data")
        self.demo = g("PING_DEMO", "") == "1"
        self.router_url = g("ROUTER_URL", "http://192.168.0.1")
        self.router_user = g("ROUTER_USER", "admin")
        self.router_password = g("ROUTER_PASSWORD", "")
        self.peek_url = g("PEEK_URL", "").rstrip("/")
        self.peek_user = g("PEEK_USER", "")
        self.peek_password = g("PEEK_PASSWORD", "")
        self.deco_url = g("DECO_URL", "").rstrip("/")
        self.deco_user = g("DECO_USER", "admin")
        self.deco_password = g("DECO_PASSWORD", "")
        try:
            self.poll_seconds = max(1.0, float(g("PING_POLL", "3")))
        except ValueError:
            self.poll_seconds = 3.0
        # De router geeft snelheden in bytes per seconde (nog te controleren op de BE230)
        self.speed_unit = g("PING_SPEED_UNIT", "bytes")
        self.peek_refresh = 60.0

    def problems(self):
        out = []
        if not self.demo:
            if not self.user or len(self.password) < 8:
                out.append("PING_USER en PING_PASSWORD (minimaal 8 tekens) zijn verplicht")
            if not self.router_password:
                out.append("ROUTER_PASSWORD ontbreekt")
        elif not self.user:
            self.user, self.password = "demo", "demodemo"
        return out
