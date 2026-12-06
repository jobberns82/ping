"""Voegt routergegevens, Peek-namen en onze eigen opslag samen tot één lijst."""
from .oui import vendor_from_name
from .util import guess_icon, is_private_mac, norm_mac, VALID_ICONS


def _usage(usage, mac, now):
    if usage is None:
        return {"today": 0, "week": 0, "month": 0}
    return {"today": usage.sum_days(mac, 1, now), "week": usage.sum_days(mac, 7, now), "month": usage.sum_days(mac, 30, now)}


def _pick(mac, own, p, router_name, ip, oui):
    """Naam, notitie, icoon en fabrikant: eigen keuze gaat voor Peek, Peek gaat voor de router."""
    name = (own.get("name") or "").strip() or (p.get("name") or "").strip() or router_name or ip or mac
    note = own.get("note") or p.get("note") or ""
    vendor = (p.get("vendor") or "") or (oui.lookup(mac) if oui else "") or vendor_from_name(name, router_name)
    icon = own.get("icon") if own.get("icon") in VALID_ICONS else None
    if not icon:
        icon = p.get("icon") if p.get("icon") in VALID_ICONS else guess_icon(name, router_name, vendor)
    return name, note, icon, vendor


def build_devices(router_devices, peek_names, store, now, usage=None, blocked=(), oui=None, conn=None):
    devices, online = [], set()
    for d in router_devices:
        mac = norm_mac(d.get("mac"))
        if not mac:
            continue
        online.add(mac)
        p = peek_names.get(mac) or {}
        router_name = (d.get("name") or "").strip()
        own = store.own(mac)
        name, note, icon, vendor = _pick(mac, own, p, router_name, d.get("ip"), oui)
        store.touch(mac, d.get("ip"), router_name or name, now)
        devices.append({
            "mac": mac, "ip": d.get("ip") or "", "name": name, "router_name": router_name,
            "note": note, "icon": icon, "vendor": vendor, "own": own,
            "private_mac": is_private_mac(mac),
            "online": True,
            "down_bps": int(d.get("down_bps") or 0), "up_bps": int(d.get("up_bps") or 0),
            "traffic": d.get("traffic"), "online_seconds": d.get("online_seconds"),
            "in_peek": bool(p), "last_seen": now, **_usage(usage, mac, now),
            "new": store.is_new(mac, now), "blocked": mac in blocked,
            "conn": (conn or {}).get(mac, ""),
        })
    for mac, rec in store.offline_devices(online).items():
        p = peek_names.get(mac) or {}
        own = rec.get("own") or {}
        name, note, icon, vendor = _pick(mac, own, p, rec.get("name") or "", rec.get("ip"), oui)
        devices.append({
            "mac": mac, "ip": rec.get("ip") or "", "name": name, "router_name": rec.get("name") or "",
            "note": note, "icon": icon, "vendor": vendor, "own": dict(own),
            "private_mac": is_private_mac(mac),
            "online": False, "down_bps": 0, "up_bps": 0, "traffic": None, "online_seconds": None,
            "in_peek": bool(p), "last_seen": rec.get("last"), **_usage(usage, mac, now),
            "new": False, "blocked": mac in blocked, "conn": "",
        })
    # Eerst actief (druk), dan online, dan offline; daarna op naam
    devices.sort(key=lambda x: (not x["online"], -(x["down_bps"] + x["up_bps"]), x["name"].lower()))
    return devices
