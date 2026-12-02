"""
Smart Home / IoT control over your local Wi-Fi using real, open protocols:

  protocol      config JSON example
  -----------   -------------------------------------------------------------
  homeassistant {"entity_id": "light.bedroom"}   (+ HOME_ASSISTANT_URL / TOKEN in .env)
  tasmota       {"host": "192.168.0.50"}          (Sonoff/Tasmota smart plugs & switches)
  shelly        {"host": "192.168.0.51", "gen": 2}
  esphome       {"host": "192.168.0.52", "domain": "light", "name": "desk_lamp"}
  http          {"on_url": "...", "off_url": "...", "status_url": "...", "method": "GET"}

A command is reported as successful ONLY when the device actually answers.
"""
import json
import time
import urllib.parse

import requests

from .. import database as db
from ..config import env

TIMEOUT = 8


class DeviceError(Exception):
    pass


def list_devices():
    rows = db.query("SELECT * FROM devices ORDER BY room, name")
    for r in rows:
        try:
            r["config"] = json.loads(r["config"] or "{}")
        except ValueError:
            r["config"] = {}
    return rows


def get(did: int):
    r = db.query_one("SELECT * FROM devices WHERE id=?", (did,))
    if not r:
        raise DeviceError("ডিভাইস পাওয়া যায়নি")
    r["config"] = json.loads(r["config"] or "{}")
    return r


def find_by_name(name: str):
    name = name.lower().strip()
    for d in list_devices():
        if d["name"].lower() == name or name in d["name"].lower() or (d["room"] and name in f"{d['room']} {d['name']}".lower()):
            return d
    return None


def add(name, kind, protocol, cfg, room=""):
    if protocol not in ("homeassistant", "tasmota", "shelly", "esphome", "http"):
        raise DeviceError("অসমর্থিত protocol")
    return db.execute("INSERT INTO devices(name,room,kind,protocol,config,created_at) VALUES(?,?,?,?,?,?)",
                      (name, room, kind, protocol, json.dumps(cfg), time.time()))


def delete(did):
    db.execute("DELETE FROM devices WHERE id=?", (did,))


def _req(method, url, **kw):
    try:
        r = requests.request(method, url, timeout=TIMEOUT, **kw)
    except requests.RequestException as e:
        raise DeviceError(f"ডিভাইসে সংযোগ হয়নি ({url.split('/')[2] if '//' in url else url}): {e.__class__.__name__}")
    if r.status_code >= 400:
        raise DeviceError(f"ডিভাইস error HTTP {r.status_code}: {r.text[:150]}")
    try:
        return r.json()
    except ValueError:
        return {"raw": r.text[:300]}


# ---------- Home Assistant ----------
def _ha(method, path, body=None):
    url, token = env("HOME_ASSISTANT_URL").rstrip("/"), env("HOME_ASSISTANT_TOKEN")
    if not url or not token:
        raise DeviceError(".env ফাইলে HOME_ASSISTANT_URL ও HOME_ASSISTANT_TOKEN দিন")
    return _req(method, f"{url}/api/{path}", headers={"Authorization": f"Bearer {token}"}, json=body)


def ha_entities():
    states = _ha("GET", "states")
    return [{"entity_id": s["entity_id"], "state": s["state"], "name": s.get("attributes", {}).get("friendly_name")}
            for s in states if isinstance(s, dict)]


def _ha_control(cfg, action, value):
    eid = cfg["entity_id"]
    domain = eid.split(".")[0]
    if action == "status":
        s = _ha("GET", f"states/{eid}")
        return s.get("state"), s.get("attributes", {})
    if domain == "lock":
        service = "lock" if action == "on" else "unlock"
        _ha("POST", f"services/lock/{service}", {"entity_id": eid})
    elif domain == "climate" and action == "set":
        _ha("POST", "services/climate/set_temperature", {"entity_id": eid, "temperature": float(value)})
    elif domain == "light" and action == "set":
        _ha("POST", "services/light/turn_on", {"entity_id": eid, "brightness_pct": int(value)})
    elif domain == "fan" and action == "set":
        _ha("POST", "services/fan/set_percentage", {"entity_id": eid, "percentage": int(value)})
    elif domain == "media_player" and action == "set":
        _ha("POST", "services/media_player/volume_set", {"entity_id": eid, "volume_level": float(value) / 100})
    else:
        service = {"on": "turn_on", "off": "turn_off", "toggle": "toggle"}[action]
        target_domain = domain if domain in ("light", "switch", "fan", "climate", "media_player", "input_boolean") \
            else "homeassistant"
        _ha("POST", f"services/{target_domain}/{service}", {"entity_id": eid})
    s = _ha("GET", f"states/{eid}")
    return s.get("state"), s.get("attributes", {})


# ---------- Tasmota ----------
def _tasmota(cfg, action, value):
    base = f"http://{cfg['host']}/cm"
    if action == "status":
        p = _req("GET", base, params={"cmnd": "Power"})
        sensors = _req("GET", base, params={"cmnd": "Status 10"}).get("StatusSNS", {})
        return str(p.get("POWER", p.get("POWER1", "unknown"))).lower(), sensors
    if action == "set":
        r = _req("GET", base, params={"cmnd": f"Dimmer {int(value)}"})
        return "on", r
    cmd = {"on": "Power On", "off": "Power Off", "toggle": "Power Toggle"}[action]
    r = _req("GET", base, params={"cmnd": cmd})
    return str(r.get("POWER", r.get("POWER1", "unknown"))).lower(), r


# ---------- Shelly ----------
def _shelly(cfg, action, value):
    host, gen = cfg["host"], int(cfg.get("gen", 1))
    if gen >= 2:
        if action == "status":
            r = _req("GET", f"http://{host}/rpc/Switch.GetStatus", params={"id": 0})
            return "on" if r.get("output") else "off", r
        if action == "toggle":
            _req("GET", f"http://{host}/rpc/Switch.Toggle", params={"id": 0})
        else:
            _req("GET", f"http://{host}/rpc/Switch.Set", params={"id": 0, "on": "true" if action == "on" else "false"})
        r = _req("GET", f"http://{host}/rpc/Switch.GetStatus", params={"id": 0})
        return "on" if r.get("output") else "off", r
    if action == "status":
        r = _req("GET", f"http://{host}/relay/0")
    else:
        r = _req("GET", f"http://{host}/relay/0", params={"turn": action if action != "set" else "on"})
    return "on" if r.get("ison") else "off", r


# ---------- ESPHome ----------
def _esphome(cfg, action, value):
    base = f"http://{cfg['host']}/{cfg.get('domain', 'switch')}/{urllib.parse.quote(cfg['name'])}"
    if action == "status":
        r = _req("GET", base)
        return str(r.get("state", "unknown")).lower(), r
    path = {"on": "turn_on", "off": "turn_off", "toggle": "toggle", "set": "turn_on"}[action]
    params = {"brightness": int(int(value) * 2.55)} if action == "set" else None
    _req("POST", f"{base}/{path}", params=params)
    r = _req("GET", base)
    return str(r.get("state", "unknown")).lower(), r


# ---------- Generic HTTP ----------
def _http(cfg, action, value):
    method = cfg.get("method", "GET").upper()
    headers = cfg.get("headers", {})
    key = {"on": "on_url", "off": "off_url", "toggle": "toggle_url", "status": "status_url", "set": "set_url"}[action]
    url = cfg.get(key)
    if not url:
        raise DeviceError(f"এই ডিভাইসের জন্য '{key}' কনফিগার করা নেই")
    url = url.replace("{value}", str(value or ""))
    r = _req(method if action != "status" else "GET", url, headers=headers)
    state = action if action in ("on", "off") else str(r.get("state", r.get("raw", "ok")))[:40]
    return state, r


HANDLERS = {"homeassistant": _ha_control, "tasmota": _tasmota, "shelly": _shelly, "esphome": _esphome, "http": _http}


def control(did: int, action: str, value=None):
    if action not in ("on", "off", "toggle", "status", "set"):
        raise DeviceError("action হবে on/off/toggle/status/set")
    d = get(did)
    state, detail = HANDLERS[d["protocol"]](d["config"], action, value)
    db.execute("UPDATE devices SET state=?, last_seen=? WHERE id=?", (str(state), time.time(), did))
    return {"device": d["name"], "action": action, "state": state, "detail": detail}


def check_all():
    """Status report of all devices; unreachable devices create an alert."""
    report = []
    for d in list_devices():
        try:
            res = control(d["id"], "status")
            report.append({"id": d["id"], "name": d["name"], "ok": True, "state": res["state"], "detail": res["detail"]})
        except DeviceError as e:
            report.append({"id": d["id"], "name": d["name"], "ok": False, "error": str(e)})
    return report
