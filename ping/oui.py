"""Fabrikant opzoeken op de eerste 6 tekens van het MAC-adres (IEEE-lijst). Valt terug op raden op naam."""
import csv
import io
import json
import os
import re
import threading
import time

import requests

from .util import is_private_mac, norm_mac

URL = "https://standards-oui.ieee.org/oui/oui.csv"
MAX_AGE = 30 * 24 * 3600
SUFFIX = re.compile(r"[,\s]+(inc\.?|ltd\.?|llc|gmbh|co\.?,?\s?ltd\.?|corp(oration)?\.?|b\.?v\.?|s\.?a\.?|ag|plc|limited|company|co\.?)\.?$", re.I)

NAME_VENDORS = [
    ("Apple", ("iphone", "ipad", "macbook", "imac", "mac-", "homepod", "appletv", "apple", "airpods", "watch")),
    ("Samsung", ("galaxy", "samsung")),
    ("Google", ("pixel", "google", "chromecast", "nest")),
    ("Sonos", ("sonos",)),
    ("Amazon", ("echo", "kindle", "fire-")),
    ("LG", ("lgwebos", "lg-")),
    ("Philips", ("philips", "hue")),
    ("tado", ("tado",)),
    ("HomeWizard", ("hw-", "homewizard")),
    ("Enphase", ("envoy", "enphase")),
    ("TP-Link", ("deco", "tp-link", "tplink")),
    ("Brother", ("brw",)),
]


def clean(name):
    name = (name or "").strip()
    for _ in range(2):
        name = SUFFIX.sub("", name).strip(" ,.")
    return name[:40]


def parse_csv(text):
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 3 and re.fullmatch(r"[0-9A-Fa-f]{6}", row[1].strip()):
            out[row[1].strip().lower()] = clean(row[2])
    return out


def vendor_from_name(*names):
    text = " ".join(n for n in names if n).lower()
    for vendor, words in NAME_VENDORS:
        if any(w in text for w in words):
            return vendor
    return ""


class Oui:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "oui.json") if data_dir else None
        self.table, self.updated, self.error = {}, 0.0, ""
        self.busy = False
        self._load()

    def _load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.table, self.updated = d.get("table", {}), d.get("updated", 0)
        except (OSError, ValueError):
            pass

    def lookup(self, mac):
        m = norm_mac(mac)
        if len(m) != 12 or is_private_mac(m):
            return ""
        return self.table.get(m[:6], "")

    def refresh(self, fetch=None):
        """Haalt de lijst bij IEEE. Mislukt dat, dan blijft de oude lijst staan."""
        self.busy = True
        try:
            text = fetch() if fetch else requests.get(URL, timeout=60, headers={"User-Agent": "ping-netwerkoverzicht"}).text
            table = parse_csv(text)
            if len(table) < 1000 and not fetch:
                raise RuntimeError("lijst lijkt onvolledig")
            self.table, self.updated, self.error = table, time.time(), ""
            if self.path:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"table": table, "updated": self.updated}, f)
                os.replace(tmp, self.path)
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"[:160]
        finally:
            self.busy = False

    def start(self):
        if self.table and time.time() - self.updated < MAX_AGE:
            return
        threading.Thread(target=self.refresh, name="oui", daemon=True).start()

    def status(self):
        return {"count": len(self.table), "updated": self.updated, "error": self.error, "busy": self.busy}
