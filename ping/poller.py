"""Vraagt de router elke paar seconden om de status en bewaart het resultaat. Eén sessie, één lijn naar de router."""
import threading
import time
from collections import deque

from .merge import build_devices
from .usage import Usage
from .util import norm_mac


HOLD_SECONDS = 600
FAST_INTERVAL = 0.5     # snelste tempo als er live naar een apparaat gekeken wordt
FAST_TTL = 8.0          # zonder nieuwe vraag van de pagina gaat Ping hierna terug naar het gewone tempo
FAST_MAX = 600.0        # hooguit 10 minuten achter elkaar snel
LIVE_KEEP = 900         # metingen per apparaat in het geheugen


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
        self.live = {}                   # mac -> laatste metingen (t, down, up), alleen in het geheugen
        self.ticks = deque(maxlen=30)    # tijdstippen van geslaagde metingen
        self.fast_until = self.fast_since = self.fast_last = 0.0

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
            t0 = time.time()
            self.tick()
            fails = fails + 1 if self.error else 0
            if self.is_fast() and not self.error:
                self._stop.wait(max(0.05, FAST_INTERVAL - (time.time() - t0)))   # zo snel als de router aankan
            else:
                self._stop.wait(min(30.0, self.interval * (1 + fails)))

    def is_fast(self, now=None):
        now = now or time.time()
        return now < self.fast_until and now - self.fast_since < FAST_MAX

    def watch(self, mac, seconds=60, now=None):
        """Een pagina kijkt live naar dit apparaat: tijdelijk sneller meten en de laatste metingen teruggeven."""
        now = now or time.time()
        if now - self.fast_last > 15:
            self.fast_since = now
        self.fast_last, self.fast_until = now, now + FAST_TTL
        with self.lock:
            rij = [[round(t, 2), dn, up] for (t, dn, up) in self.live.get(mac, ()) if t >= now - seconds]
            tk = list(self.ticks)
        gaten = [b - a for a, b in zip(tk, tk[1:])]
        elke = sum(gaten[-10:]) / len(gaten[-10:]) if gaten else 0.0
        return {"samples": rij, "every": round(elke, 2), "fast": self.is_fast(now), "now": round(now, 2)}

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
            self.ticks.append(now)
            for d in devices:
                if d["online"]:
                    self.live.setdefault(d["mac"], deque(maxlen=LIVE_KEEP)).append((now, d["down_bps"], d["up_bps"]))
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
