"""Voegt routergegevens, Peek-namen en onze eigen opslag samen tot één lijst."""
from .util import guess_icon, is_private_mac, norm_mac, VALID_ICONS


def _usage(usage, mac, now):
    if usage is None:
        return {"today": 0, "week": 0, "month": 0}
    return {"today": usage.sum_days(mac, 1, now), "week": usage.sum_days(mac, 7, now), "month": usage.sum_days(mac, 30, now)}


def build_devices(router_devices, peek_names, store, now, usage=None, blocked=()):
    devices, online = [], set()
    for d in router_devices:
        mac = norm_mac(d.get("mac"))
        if not mac:
            continue
        online.add(mac)
        p = peek_names.get(mac) or {}
        router_name = (d.get("name") or "").strip()
        name = (p.get("name") or "").strip() or router_name or d.get("ip") or mac
        icon = p.get("icon") if p.get("icon") in VALID_ICONS else guess_icon(name, router_name, p.get("vendor"))
        store.touch(mac, d.get("ip"), name, now)
        devices.append({
            "mac": mac, "ip": d.get("ip") or "", "name": name, "router_name": router_name,
            "note": p.get("note") or "", "icon": icon, "vendor": p.get("vendor") or "",
            "private_mac": bool(p.get("privateMac")) if p else is_private_mac(mac),
            "online": True,
            "down_bps": int(d.get("down_bps") or 0), "up_bps": int(d.get("up_bps") or 0),
            "traffic": d.get("traffic"), "online_seconds": d.get("online_seconds"),
            "in_peek": bool(p), "last_seen": now, **_usage(usage, mac, now),
            "new": store.is_new(mac, now), "blocked": mac in blocked,
        })
    for mac, rec in store.offline_devices(online).items():
        p = peek_names.get(mac) or {}
        name = (p.get("name") or "").strip() or rec.get("name") or mac
        icon = p.get("icon") if p.get("icon") in VALID_ICONS else guess_icon(name, p.get("vendor"))
        devices.append({
            "mac": mac, "ip": rec.get("ip") or "", "name": name, "router_name": rec.get("name") or "",
            "note": p.get("note") or "", "icon": icon, "vendor": p.get("vendor") or "",
            "private_mac": bool(p.get("privateMac")) if p else is_private_mac(mac),
            "online": False, "down_bps": 0, "up_bps": 0, "traffic": None, "online_seconds": None,
            "in_peek": bool(p), "last_seen": rec.get("last"), **_usage(usage, mac, now),
            "new": False, "blocked": mac in blocked,
        })
    # Eerst actief (druk), dan online, dan offline; daarna op naam
    devices.sort(key=lambda x: (not x["online"], -(x["down_bps"] + x["up_bps"]), x["name"].lower()))
    return devices
