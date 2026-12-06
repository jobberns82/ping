"""Verbruik per dag per apparaat. De router geeft een teller (traffic_usage); wij tellen het verschil bij elke meting op."""
import time

KEEP_DAYS = 35


def day_key(now):
    return time.strftime("%Y-%m-%d", time.localtime(now))


class Usage:
    def __init__(self, data):
        self.d = data.setdefault("usage", {})
        self.d.setdefault("days", {})
        self.d.setdefault("last", {})

    def add(self, devices, now):
        """devices: lijst met mac (genormaliseerd) en traffic. Geeft aan of er iets veranderde."""
        today = self.d["days"].setdefault(day_key(now), {})
        last = self.d["last"]
        for mac, traffic in devices:
            if traffic is None:
                continue
            prev = last.get(mac)
            if prev is None:
                delta = 0                      # eerste meting: geen verleden bekend
            elif traffic >= prev:
                delta = traffic - prev
            else:
                delta = traffic                # teller begon opnieuw (apparaat verbond opnieuw)
            last[mac] = traffic
            if delta:
                today[mac] = today.get(mac, 0) + delta
        old = sorted(self.d["days"])[:-KEEP_DAYS]
        for k in old:
            del self.d["days"][k]

    def sum_days(self, mac, n, now):
        """Verbruik over de laatste n dagen (vandaag meegeteld)."""
        keys = sorted(self.d["days"])[-n:]
        return sum(self.d["days"][k].get(mac, 0) for k in keys)

    def total_days(self, n):
        keys = sorted(self.d["days"])[-n:]
        return sum(sum(self.d["days"][k].values()) for k in keys)

    def history(self, mac, n, now):
        """[(dag, bytes)] voor de laatste n kalenderdagen, ook dagen zonder verkeer."""
        out = []
        for i in range(n - 1, -1, -1):
            k = day_key(now - i * 86400)
            out.append({"day": k, "bytes": self.d["days"].get(k, {}).get(mac, 0)})
        return out
