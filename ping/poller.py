"""Vraagt de router elke paar seconden om de status en bewaart het resultaat. Eén sessie, één lijn naar de router."""
import threading
import time
from collections import deque

from .merge import build_devices
from .usage import Usage
from .util import norm_mac


HOLD_SECONDS = 600


def _netwerkfout(e):
    """Verbinding kwijt of time-out: dan is er niemand ingelogd, gewoon snel opnieuw proberen."""
    import requests
    return isinstance(e, (OSError, TimeoutError, requests.exceptions.RequestException))


class Poller:
    def __init__(self, source, store, peek, interval=3.0, peek_refresh=60.0, history=120, oui=None, deco=None):
        self.source, self.store, self.peek, self.oui, self.deco = source, store, peek, oui, deco
        self.interval, self.peek_refresh = interval, peek_refresh
        self.lock = threading.Lock()
        self.snapshot = None
        self.raw = None
        self.error = ""
        self.updated = 0.0
        self.history = deque(maxlen=history)
        self.usage = Usage(store.data)
        self._peek_at = 0.0
        self._stop = threading.Event()
        self.was_held = False
        self.hold_until = 0.0   # na uitgelogd worden niet meteen opnieuw inloggen
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._loop, name="poller", daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()
        self.source.close()

    def _loop(self):
        fails = 0
        while not self._stop.is_set():
            if time.time() < self.hold_until:
                self._stop.wait(1.0)
                continue
            self.tick()
            fails = fails + 1 if self.error else 0
            self._stop.wait(min(30.0, self.interval * (1 + fails)))

    def tick(self, now=None):
        now = now or time.time()
        if self.peek.enabled and now - self._peek_at >= self.peek_refresh:
            self._peek_at = now
            self.peek.refresh()
        try:
            data = self.source.fetch()
        except Exception as e:
            with self.lock:
                self.error = f"{type(e).__name__}: {e}"[:200]
                if (self.updated or self.was_held) and not _netwerkfout(e):
                    # Ping werkte net nog en wordt nu geweigerd: iemand anders is ingelogd op de router.
                    # Niet meteen opnieuw inloggen, want dat gooit die ander er weer uit.
                    self.hold_until = now + HOLD_SECONDS
                    self.error = "Iemand is ingelogd op de router. Ping probeert het over 10 minuten opnieuw."
                    self.updated = 0.0
                    self.was_held = True
            if now < self.hold_until:
                try:
                    self.source.close()
                except Exception:
                    pass
            return
        self.was_held = False
        if self.store.data.get("baseline") is None:
            self.store.data["baseline"] = now   # vanaf nu telt een onbekend apparaat als nieuw
        with self.lock:
            self.usage.add([(norm_mac(d["mac"]), d.get("traffic")) for d in data["devices"]], now)
        blocked = self.source.blocked_macs() if hasattr(self.source, "blocked_macs") else set()
        self.raw = data
        devices = build_devices(data["devices"], self.peek.names, self.store, now, self.usage, blocked, self.oui, self._conn())
        down = sum(d["down_bps"] for d in devices)
        up = sum(d["up_bps"] for d in devices)
        with self.lock:
            self.snapshot = {"devices": devices, "info": data.get("info", {})}
            self.store.dirty = True
            self.error, self.updated = "", now
            self.history.append({"t": round(now), "down": down, "up": up})
        self.store.save()

    def rebuild(self):
        """Na een wijziging van naam of icoon meteen opnieuw samenvoegen, zonder op de volgende meting te wachten."""
        if self.raw is None:
            return
        now = time.time()
        blocked = self.source.blocked_macs() if hasattr(self.source, "blocked_macs") else set()
        devices = build_devices(self.raw["devices"], self.peek.names, self.store, now, self.usage, blocked, self.oui, self._conn())
        with self.lock:
            if self.snapshot is not None:
                self.snapshot = {"devices": devices, "info": self.snapshot["info"]}

    def _conn(self):
        return self.deco.view()["conn"] if self.deco is not None else None

    def view(self):
        with self.lock:
            snap = self.snapshot or {"devices": [], "info": {}}
            return {
                "devices": list(snap["devices"]), "info": dict(snap["info"]),
                "error": self.error, "updated": self.updated, "history": list(self.history),
            }
