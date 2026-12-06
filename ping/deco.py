"""Alleen lezen: kijkt wat de Deco over zijn nodes en apparaten meldt. Doet niets met wifi-instellingen."""
import threading
from enum import Enum

_GEVOELIG = ("pass", "pwd", "secret", "token", "stok", "key")


def _plat(o, diep=0):
    if diep > 3:
        return str(o)
    if isinstance(o, Enum):
        return f"{o.name} ({o.value})"
    if isinstance(o, (str, int, float, bool)) or o is None:
        return o
    if isinstance(o, dict):
        return {str(k): ("***" if any(w in str(k).lower() for w in _GEVOELIG) else _plat(v, diep + 1)) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [_plat(v, diep + 1) for v in o]
    if hasattr(o, "__dict__"):
        return _plat({k: v for k, v in vars(o).items() if not k.startswith("_")}, diep + 1)
    return str(o)


class DecoProbe:
    def __init__(self, url, user, password):
        self.url, self.user, self.password = url, user, password
        self.lock = threading.Lock()

    @property
    def enabled(self):
        return bool(self.url and self.password)

    def probe(self):
        from tplinkrouterc6u import TPLinkDecoClient
        out = {}
        with self.lock:
            # De Deco heeft een eigen (zelf ondertekend) certificaat: alleen voor deze lokale verbinding niet controleren.
            try:
                c = TPLinkDecoClient(self.url, self.password, verify_ssl=False)
            except TypeError:
                try:
                    c = TPLinkDecoClient(self.url, self.password, self.user, verify_ssl=False)
                except TypeError:
                    c = TPLinkDecoClient(self.url, self.password)
                    if hasattr(c, "_verify_ssl"):
                        c._verify_ssl = False
            c.authorize()
            try:
                try:
                    out["nodes"] = _plat(c.get_mesh_nodes())
                except Exception as e:
                    out["nodes"] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
                try:
                    st = c.get_status()
                    devs = list(getattr(st, "devices", []) or [])
                    out["apparaten_totaal"] = len(devs)
                    out["voorbeeld"] = [_plat({k: getattr(d, k, None) for k in ("type", "signal", "ap_name", "ssid", "frequency", "hostname", "macaddr", "ipaddr", "down_speed", "up_speed", "active")}) for d in devs[:8]]
                except Exception as e:
                    out["status"] = "fout: " + type(e).__name__ + ": " + str(e)[:120]
            finally:
                try:
                    c.logout()
                except Exception:
                    pass
        return out
