"""Web request actions (REST APIs, webhooks, Home Assistant).

  request:{"method": "POST", "url": "https://...", "headers": {...}, "body": ...}
  ha:light.toggle light.living_room          Home Assistant service with a target entity
  ha:scene.turn_on {"entity_id": "scene.movie"}   ... or with service data as JSON

The Home Assistant address and token are app settings (Options tab), not part of the action.
"""
import json, urllib.request, urllib.error, ssl

HA = {"url": "", "token": ""}      # set by the agent / GUI from the config
TIMEOUT = 8


def parse_request(text):
    """JSON text -> dict with method, url, headers, body. Raises ValueError."""
    try:
        r = json.loads(text)
    except ValueError as e:
        raise ValueError(f"request is not valid JSON ({e.msg})")
    if not isinstance(r, dict) or not str(r.get("url", "")).startswith(("http://", "https://")):
        raise ValueError("request needs a url starting with http:// or https://")
    method = str(r.get("method") or ("POST" if r.get("body") not in (None, "") else "GET")).upper()
    headers = r.get("headers") or {}
    if not isinstance(headers, dict):
        raise ValueError("headers must be an object")
    return {"method": method, "url": r["url"], "headers": {str(k): str(v) for k, v in headers.items()},
            "body": r.get("body")}


def make_request(method="GET", url="", headers=None, body=None):
    d = {"method": method, "url": url}
    if headers:
        d["headers"] = headers
    if body not in (None, ""):
        d["body"] = body
    return "request:" + json.dumps(d, ensure_ascii=False, separators=(", ", ": "))


def parse_ha(text):
    """'light.toggle light.kitchen' -> ('light', 'toggle', {'entity_id': 'light.kitchen'}). Raises ValueError."""
    text = text.strip()
    svc, _, rest = text.partition(" ")
    domain, dot, service = svc.partition(".")
    if not (domain and dot and service):
        raise ValueError("Home Assistant service must look like domain.service (e.g. light.toggle)")
    rest = rest.strip()
    if not rest:
        data = {}
    elif rest.startswith("{"):
        try:
            data = json.loads(rest)
        except ValueError as e:
            raise ValueError(f"service data is not valid JSON ({e.msg})")
    else:
        data = {"entity_id": rest}
    return domain, service, data


def _send(method, url, headers, body):
    data = None
    headers = dict(headers)
    if body not in (None, ""):
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
        else:
            data = str(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    req.add_header("User-Agent", "MagioRemoteBridge")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl.create_default_context()) as r:
            return r.status, r.read(4096).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(1024).decode("utf-8", "replace")


def run_request(text):
    r = parse_request(text)
    return _send(r["method"], r["url"], r["headers"], r["body"])


def _ha_base():
    url = (HA.get("url") or "").strip().rstrip("/")
    if not url or not HA.get("token"):
        raise ValueError("Home Assistant is not set up (Options → Home Assistant)")
    return url, {"Authorization": "Bearer " + HA["token"].strip()}


def run_ha(text):
    domain, service, data = parse_ha(text)
    url, headers = _ha_base()
    return _send("POST", f"{url}/api/services/{domain}/{service}", headers, data)


def ha_check(url, token):
    """Test the connection; returns (ok, message)."""
    old = dict(HA)
    HA.update(url=url, token=token)
    try:
        base, headers = _ha_base()
        code, text = _send("GET", base + "/api/", headers, None)
        if code == 200:
            return True, "Connected"
        if code == 401:
            return False, "The token was refused (401)"
        return False, f"Home Assistant answered {code}"
    except ValueError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Cannot connect: {getattr(e, 'reason', e)}"
    finally:
        HA.clear(); HA.update(old)


def ha_entities():
    """[(entity_id, friendly name)] from Home Assistant, or [] if unavailable."""
    try:
        base, headers = _ha_base()
        req = urllib.request.Request(base + "/api/states", headers=headers)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            states = json.loads(r.read())
        return sorted((s["entity_id"], s.get("attributes", {}).get("friendly_name", "")) for s in states)
    except Exception:
        return []


def ha_services():
    """['light.toggle', ...] from Home Assistant, or []."""
    try:
        base, headers = _ha_base()
        req = urllib.request.Request(base + "/api/services", headers=headers)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            doms = json.loads(r.read())
        return sorted(f"{d['domain']}.{s}" for d in doms for s in d.get("services", {}))
    except Exception:
        return []
