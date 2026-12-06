"""Kleine JSON-opslag: welke apparaten zijn gezien en wanneer."""
import json
import os
import tempfile
import threading
import time


class Store:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "ping.json") if data_dir else None
        self.lock = threading.Lock()
        self.data = {"devices": {}, "baseline": None}
        self.dirty = False
        self._saved = 0.0
        self.load()

    def load(self):
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("devices"), dict):
                d.setdefault("baseline", None)
                self.data = d
        except (OSError, ValueError):
            pass

    def touch(self, mac, ip, name, now=None):
        """Noteert dat een apparaat nu online is. Geeft het record terug."""
        now = now or time.time()
        with self.lock:
            rec = self.data["devices"].get(mac)
            if rec is None:
                rec = {"first": now, "last": now, "ip": ip, "name": name}
                self.data["devices"][mac] = rec
                self.dirty = True
            else:
                if rec.get("ip") != ip or rec.get("name") != name:
                    rec["ip"], rec["name"] = ip, name
                    self.dirty = True
                rec["last"] = now
            return dict(rec)

    def own(self, mac):
        with self.lock:
            return dict((self.data["devices"].get(mac) or {}).get("own") or {})

    def set_own(self, mac, name="", note="", icon=""):
        """Eigen naam, notitie en icoon. Leeg = terug naar standaard. Alleen voor bekende apparaten."""
        with self.lock:
            rec = self.data["devices"].get(mac)
            if rec is None:
                return False
            own = {k: v for k, v in (("name", name), ("note", note), ("icon", icon)) if v}
            if own:
                rec["own"] = own
            else:
                rec.pop("own", None)
            self.dirty = True
            return True

    def forget(self, mac):
        with self.lock:
            existed = self.data["devices"].pop(mac, None) is not None
            self.dirty = self.dirty or existed
            return existed

    def ack_new(self):
        with self.lock:
            for rec in self.data["devices"].values():
                rec["ack"] = True
            self.dirty = True

    def is_new(self, mac, now):
        """Nieuw = voor het eerst gezien na de eerste start, minder dan 24 uur geleden, nog niet als bekend gemarkeerd."""
        with self.lock:
            rec = self.data["devices"].get(mac) or {}
        base = self.data.get("baseline")
        if base is None:
            return False          # nog geen geslaagde meting: alles wat er staat is gewoon bekend
        first = rec.get("first", 0)
        return bool(first > base + 120 and now - first < 86400 and not rec.get("ack"))

    def offline_devices(self, online_macs):
        with self.lock:
            return {m: dict(r) for m, r in self.data["devices"].items() if m not in online_macs}

    def save(self, force=False):
        """Schrijft hooguit elke 30 seconden, tenzij force."""
        if not self.path:
            return
        with self.lock:
            now = time.time()
            if not force and (not self.dirty or now - self._saved < 30):
                return
            snapshot = json.dumps(self.data)
            self.dirty = False
            self._saved = now
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(snapshot)
            os.replace(tmp, self.path)
        except OSError:
            pass
