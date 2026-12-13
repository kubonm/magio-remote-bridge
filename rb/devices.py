"""Find remote controls (HID devices with consumer-control collections)."""
import re
import hid

_BT = re.compile(r"_([0-9a-f]{12})(?:&col|[#&\\])", re.I)


def device_key(info):
    """Stable key for the physical device: Bluetooth address, or 'vid:pid' for USB."""
    p = info["path"].decode(errors="ignore") if isinstance(info["path"], bytes) else info["path"]
    m = _BT.search(p)
    if m and "00001812" in p.lower():        # HID over GATT (Bluetooth LE)
        return m.group(1).lower()
    return f"{info['vendor_id']:04x}:{info['product_id']:04x}"


def is_bluetooth_le(key):
    return bool(re.fullmatch(r"[0-9a-f]{12}", key or ""))


def bluetooth_names():
    """{address (12 hex): name} of paired Bluetooth LE devices, as Windows Settings shows them."""
    try:
        import asyncio
        from winrt.windows.devices.enumeration import DeviceInformation
        from winrt.windows.devices.bluetooth import BluetoothLEDevice

        async def find():
            infos = await DeviceInformation.find_all_async_aqs_filter(BluetoothLEDevice.get_device_selector())
            return {i.id.rsplit("-", 1)[-1].replace(":", "").lower(): i.name for i in infos}
        return asyncio.run(find())
    except Exception:
        return {}


def list_remotes():
    """[{key, name, model, bluetooth, collections}] for devices exposing consumer controls.
    name = the name Windows shows (Bluetooth settings), model = the device's own product string."""
    found = {}
    for d in hid.enumerate():
        if d.get("usage_page") != 0x0C:
            continue
        k = device_key(d)
        e = found.setdefault(k, {"key": k, "name": "", "model": "", "bluetooth": is_bluetooth_le(k),
                                 "collections": 0})
        e["collections"] += 1
        name = (d.get("product_string") or "").strip()
        if name and not e["model"]:
            e["model"] = name
    bt = bluetooth_names() if any(e["bluetooth"] for e in found.values()) else {}
    for e in found.values():
        e["name"] = bt.get(e["key"]) or e["model"] or "Unnamed device"
    return sorted(found.values(), key=lambda e: (not e["bluetooth"], e["name"]))


def open_device(key):
    """Open every consumer collection of the device. Returns list of hid.device."""
    hs = []
    for d in hid.enumerate():
        if d.get("usage_page") != 0x0C or device_key(d) != key:
            continue
        try:
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(True)
            hs.append(h)
        except OSError:
            pass
    return hs
