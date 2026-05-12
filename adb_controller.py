"""
ADB helpers for MMB desktop + mmb_engine_api.
Windows-first; uses adb from PATH or ANDROID_HOME.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from typing import Any

YOUTUBE_PKG = "com.google.android.youtube"

_adb_cached: str | None = None


def _adb_path() -> str:
    global _adb_cached
    if _adb_cached:
        return _adb_cached
    env = (os.environ.get("ADB_PATH") or "").strip().strip('"')
    if env and os.path.isfile(env):
        _adb_cached = env
        return _adb_cached
    which = shutil.which("adb")
    if which:
        _adb_cached = which
        return _adb_cached
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if home:
        cand = os.path.join(home, "platform-tools", "adb.exe" if sys.platform == "win32" else "adb")
        if os.path.isfile(cand):
            _adb_cached = cand
            return _adb_cached
    if sys.platform == "win32":
        for cand in (
            r"C:\Android\platform-tools\adb.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
            r"C:\Program Files\Android\android-sdk\platform-tools\adb.exe",
        ):
            if os.path.isfile(cand):
                _adb_cached = cand
                return _adb_cached
    _adb_cached = "adb"
    return _adb_cached


def adb_path_info() -> str:
    return _adb_path()


def adb_ok() -> bool:
    p = _adb_path()
    if p == "adb" and not shutil.which("adb"):
        return False
    if p != "adb" and not os.path.isfile(p):
        return False
    try:
        r = subprocess.run(
            [_adb_path(), "version"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        return r.returncode == 0
    except Exception:
        return False


def _run(
    args: list[str],
    *,
    timeout: float = 120,
    text: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=text,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )


def _s(serial: str, adb_args: list[str]) -> tuple[bool, str]:
    """Run: adb -s SERIAL <adb_args> (adb_args usually starts with 'shell', ...)."""
    cmd = [_adb_path(), "-s", serial] + list(adb_args)
    try:
        r = _run(cmd, timeout=120)
        out = (r.stdout or "") + (r.stderr or "")
        return (r.returncode == 0, out.strip())
    except subprocess.TimeoutExpired:
        return (False, "timeout")
    except Exception as e:
        return (False, str(e))


def restart_adb_server() -> tuple[bool, str]:
    try:
        _run([_adb_path(), "kill-server"], timeout=15)
        time.sleep(0.3)
        r = _run([_adb_path(), "start-server"], timeout=20)
        ok = r.returncode == 0
        return ok, (r.stdout or r.stderr or "")[:500]
    except Exception as e:
        return False, str(e)


def connect_many(ips: list[str]) -> dict[str, tuple[bool, str]]:
    out: dict[str, tuple[bool, str]] = {}
    for line in ips:
        line = line.strip()
        if not line:
            continue
        try:
            r = _run([_adb_path(), "connect", line], timeout=30)
            msg = (r.stdout or r.stderr or "").strip() or f"exit {r.returncode}"
            ok = "connected" in msg.lower() or "already" in msg.lower()
            out[line] = (ok, msg)
        except Exception as e:
            out[line] = (False, str(e))
    return out


def connect_endpoint(endpoint: str) -> tuple[bool, str]:
    """Run `adb connect <ip:port>` for one endpoint."""
    ep = (endpoint or "").strip()
    if not ep:
        return False, "empty endpoint"
    try:
        r = _run([_adb_path(), "connect", ep], timeout=30)
        msg = (r.stdout or r.stderr or "").strip() or f"exit {r.returncode}"
        ok = "connected" in msg.lower() or "already" in msg.lower()
        return ok, msg
    except Exception as e:
        return False, str(e)


def pair_endpoint(pair_host_port: str, pair_code: str) -> tuple[bool, str]:
    """Run `adb pair <host:port> <6-digit-code>` for wireless debugging pairing."""
    host_port = (pair_host_port or "").strip()
    code = (pair_code or "").strip()
    if not host_port or not code:
        return False, "pair host:port and code required"
    try:
        r = _run([_adb_path(), "pair", host_port, code], timeout=35)
        msg = (r.stdout or r.stderr or "").strip() or f"exit {r.returncode}"
        ml = msg.lower()
        ok = r.returncode == 0 and (
            "success" in ml or "paired" in ml or "pairing completed" in ml or "already paired" in ml
        )
        return ok, msg
    except Exception as e:
        return False, str(e)


def disconnect_all_wifi() -> tuple[bool, str]:
    try:
        r = _run([_adb_path(), "disconnect"], timeout=20)
        return r.returncode == 0, (r.stdout or r.stderr or "").strip()
    except Exception as e:
        return False, str(e)


def parse_ipv4_addresses_from_ip_addr(text: str) -> list[str]:
    """Non-loopback IPv4s from `ip -4 addr show` output."""
    ips: list[str] = []
    for line in (text or "").splitlines():
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", line)
        if m:
            ip = m.group(1)
            if not ip.startswith("127."):
                ips.append(ip)
    return ips


def parse_any_ipv4(text: str) -> list[str]:
    """Extract all non-loopback IPv4 addresses from arbitrary shell text."""
    ips: list[str] = []
    for m in re.finditer(r"\b(\d+\.\d+\.\d+\.\d+)\b", text or ""):
        ip = m.group(1)
        if ip.startswith("127."):
            continue
        if ip not in ips:
            ips.append(ip)
    return ips


_BAD_IFACE_PREFIXES = (
    "lo",
    "rndis",
    "usb",
    "rmnet",
    "ccmni",
    "dummy",
    "p2p",
    "ifb",
    "sit",
    "tun",
    "v4-rmnet",
)


def _iface_is_bad(name: str) -> bool:
    n = (name or "").lower()
    return any(n.startswith(p) for p in _BAD_IFACE_PREFIXES)


def device_primary_lan_ip(serial: str) -> str | None:
    """Best-effort LAN IPv4 for WiFi ADB — prefer real WiFi, avoid USB-tether / cellular iface IPs."""
    # Fast path: common WiFi / dock interface names first.
    for iface in ("wlan0", "wlan1", "wlan2", "wlp2s0", "eth0", "ap_br_wlan0"):
        ok, out = _s(serial, ["shell", "ip", "-4", "addr", "show", iface])
        if not ok or not (out or "").strip():
            continue
        ips = parse_ipv4_addresses_from_ip_addr(out)
        if ips:
            return ips[0]

    # Prefer active default-route source IP (usually the interface actually used for internet).
    for route_cmd in (
        ["shell", "ip", "-4", "route", "get", "1.1.1.1"],
        ["shell", "ip", "-4", "route", "get", "8.8.8.8"],
    ):
        ok, out = _s(serial, list(route_cmd))
        if ok and out:
            m = re.search(r"\bsrc\s+(\d+\.\d+\.\d+\.\d+)\b", out)
            if m:
                ip = m.group(1)
                if not ip.startswith("127."):
                    return ip

    # Parse `ip -4 addr show` per-interface; skip USB tether / mobile data interfaces.
    ok, out = _s(serial, ["shell", "ip", "-4", "addr", "show"])
    if ok and (out or "").strip():
        current_iface = ""
        candidates: list[str] = []
        for line in out.splitlines():
            miface = re.match(r"^\d+:\s*(\S+):", line.strip())
            if miface:
                current_iface = miface.group(1)
                continue
            m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", line)
            if m and current_iface and not _iface_is_bad(current_iface):
                candidates.append(m.group(1))
        for ip in candidates:
            if ip.startswith(("192.168.", "10.", "172.")):
                return ip
        if candidates:
            return candidates[0]
        # Same `ip -4 addr show` blob but iface regex missed (unusual format): any non-loopback IP.
        ips = parse_ipv4_addresses_from_ip_addr(out)
        for ip in ips:
            if ip.startswith(("192.168.", "10.", "172.")):
                return ip
        if ips:
            return ips[0]

    # Fallback: route table source IP (common on some OEM ROMs).
    ok, out = _s(serial, ["shell", "ip", "route"])
    if ok and (out or "").strip():
        m = re.search(r"\bsrc\s+(\d+\.\d+\.\d+\.\d+)\b", out)
        if m:
            return m.group(1)

    # Android DHCP properties (works on some OEM builds where `ip` output is limited).
    for prop in (
        "dhcp.wlan0.ipaddress",
        "dhcp.wlan1.ipaddress",
        "dhcp.eth0.ipaddress",
        "dhcp.ap0.ipaddress",
    ):
        ok, out = _s(serial, ["shell", "getprop", prop])
        if not ok:
            continue
        text = (out or "").strip()
        ips = parse_any_ipv4(text)
        if ips:
            return ips[0]

    # ifconfig parsing for older/modified ROMs.
    ok, out = _s(serial, ["shell", "ifconfig"])
    if ok and (out or "").strip():
        ips = parse_any_ipv4(out)
        for ip in ips:
            if ip.startswith(("192.168.", "10.", "172.")):
                return ip
        if ips:
            return ips[0]

    return None


def endpoint_get_state(endpoint: str) -> str | None:
    """Return adb get-state for ``ip:port`` endpoint, or None on failure."""
    ep = (endpoint or "").strip()
    if not re.match(r"^\d+\.\d+\.\d+\.\d+:\d+$", ep):
        return None
    try:
        r = _run([_adb_path(), "-s", ep, "get-state"], timeout=12)
        return (r.stdout or "").strip() or None
    except Exception:
        return None


def wifi_adb_connect(serial: str, port: int = 5555) -> tuple[bool, str]:
    """
    Device attached over USB: ``adb tcpip <port>``, read LAN IP, ``adb connect IP:<port>``.

    Retries connect a few times; verifies ``get-state == device`` when possible.
    """
    # If serial is already an IP:PORT connection, it is already on WiFi ADB.
    if ":" in (serial or "") and re.match(r"^\d+\.\d+\.\d+\.\d+:\d+$", serial.strip()):
        return True, f"already connected to {serial}"

    port = int(port)
    if not (1 <= port <= 65535):
        return False, f"invalid tcp port: {port}"

    ip = device_primary_lan_ip(serial)
    if not ip:
        return False, "no IPv4 detected on device network interfaces — check phone WiFi / network"
    ok, msg = enable_tcpip_port(serial, port)
    if not ok:
        return False, f"tcpip {port} failed: {msg}"

    endpoint = f"{ip}:{port}"
    last_out = ""
    for attempt in range(1, 4):
        try:
            r = _run([_adb_path(), "connect", endpoint], timeout=40)
            last_out = ((r.stdout or "") + (r.stderr or "")).strip()
            ok_conn = r.returncode == 0 and (
                "connected" in last_out.lower() or "already connected" in last_out.lower()
            )
            if ok_conn:
                time.sleep(0.35)
                st = endpoint_get_state(endpoint)
                if st == "device":
                    return True, f"{last_out} | verified {endpoint}"
                # Some builds need a second beat before get-state succeeds.
                time.sleep(0.5)
                st2 = endpoint_get_state(endpoint)
                if st2 == "device":
                    return True, f"{last_out} | verified {endpoint}"
                if attempt < 3:
                    time.sleep(0.7)
                    continue
                return True, f"{last_out} | connect ok but verify uncertain (state={st2!r})"
            if attempt < 3:
                time.sleep(0.6)
        except Exception as e:
            last_out = str(e)
            if attempt < 3:
                time.sleep(0.6)
    return False, last_out or "adb connect failed after retries"


def enable_tcpip_5555(serial: str | None = None) -> tuple[bool, str]:
    """USB device: adb tcpip 5555 — then connect IP:5555."""
    return enable_tcpip_port(serial, 5555)


def enable_tcpip_port(serial: str | None, port: int) -> tuple[bool, str]:
    """USB device: ``adb -s SERIAL tcpip <port>`` (enables TCP/IP debugging on that port)."""
    port = int(port)
    args = [_adb_path(), "tcpip", str(port)]
    if serial:
        args = [_adb_path(), "-s", serial, "tcpip", str(port)]
    try:
        r = _run(args, timeout=25)
        msg = (r.stdout or r.stderr or "").strip()
        return r.returncode == 0, msg or "ok"
    except Exception as e:
        return False, str(e)


def list_devices() -> list[dict[str, Any]]:
    r = _run([_adb_path(), "devices", "-l"], timeout=25)
    if r.returncode != 0:
        return []
    rows: list[dict[str, Any]] = []
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for p in parts[2:]:
            if p.startswith("model:"):
                model = p.split(":", 1)[1].replace("_", " ")
                break
        if not model:
            ok, prop = _s(serial, ["shell", "getprop", "ro.product.model"])
            if ok and prop:
                model = prop.strip()
        batt = battery_percent(serial) if state == "device" else None
        rows.append(
            {
                "serial": serial,
                "state": state,
                "model": model or "?",
                "battery": batt,
                "online": state == "device",
            }
        )
    return rows


def quick_online_serials() -> list[str]:
    return [d["serial"] for d in list_devices() if d.get("online")]


def battery_percent(serial: str) -> int | None:
    ok, out = _s(serial, ["shell", "dumpsys", "battery"])
    if not ok:
        return None
    for ln in out.splitlines():
        m = re.search(r"level:\s*(\d+)", ln, re.I)
        if m:
            return int(m.group(1))
    return None


def wake_screen(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "224"])


def lock_screen(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "223"])


def sleep_screen(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "223"])


def press_home(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "3"])


def press_back(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "4"])


def press_recent(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "187"])


def open_notifications(serial: str) -> None:
    _s(serial, ["shell", "cmd", "statusbar", "expand-notifications"])


def close_notifications(serial: str) -> None:
    _s(serial, ["shell", "cmd", "statusbar", "collapse"])


def clear_recents(serial: str) -> None:
    # Try vendor command first (if supported)
    ok, _ = _s(serial, ["shell", "cmd", "activity", "recents", "clear-all"])
    if ok:
        return
    # Common path: open recents and tap "Clear all"/"Close all".
    press_recent(serial)
    time.sleep(0.7)
    if _tap_recents_clear_all(serial):
        return
    # OEM fallback taps (ColorOS/MIUI style clear button positions).
    sz = _wm_size(serial)
    if sz:
        h, w = sz
        tap_points = [
            (int(w * 0.50), int(h * 0.93)),  # bottom center
            (int(w * 0.84), int(h * 0.93)),  # bottom right
            (int(w * 0.90), int(h * 0.14)),  # top right
        ]
        for x, y in tap_points:
            _s(serial, ["shell", "input", "tap", str(x), str(y)])
            time.sleep(0.25)
    # Fallback: swipe cards away (best effort).
    for _ in range(8):
        if sz:
            h, w = sz
            x = w // 2
            _s(serial, ["shell", "input", "swipe", str(x), str(int(h * 0.80)), str(x), str(int(h * 0.18)), "220"])
            _s(serial, ["shell", "input", "swipe", str(int(w * 0.75)), str(int(h * 0.80)), str(int(w * 0.25)), str(int(h * 0.80)), "220"])
        else:
            _s(serial, ["shell", "input", "swipe", "500", "1600", "500", "380", "220"])
        time.sleep(0.2)


def volume_up(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "24"])


def volume_down(serial: str) -> None:
    _s(serial, ["shell", "input", "keyevent", "25"])


def _tap_recents_clear_all(serial: str) -> bool:
    candidates = (
        "clear all",
        "close all",
        "close all apps",
        "dismiss all",
        "remove all",
    )
    # Dump current UI tree and search node by text/content-desc/resource-id.
    _s(serial, ["shell", "uiautomator", "dump", "--compressed", "/sdcard/mmb_dump.xml"])
    ok, xml = _s(serial, ["shell", "cat", "/sdcard/mmb_dump.xml"])
    if not ok or not xml:
        return False
    low = xml.lower()
    # Quick check to avoid regex work when no candidate text exists.
    if not any(c in low for c in candidates) and "clear_all" not in low and "close_all" not in low:
        return False
    node_re = re.compile(r"<node[^>]+>")
    b_re = re.compile(r'bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]"')
    for node in node_re.findall(xml):
        nlow = node.lower()
        if not (
            any(c in nlow for c in candidates)
            or "clear_all" in nlow
            or "close_all" in nlow
            or "dismiss_all" in nlow
        ):
            continue
        bm = b_re.search(node)
        if not bm:
            continue
        x1, y1, x2, y2 = [int(bm.group(i)) for i in range(1, 5)]
        x = (x1 + x2) // 2
        y = (y1 + y2) // 2
        _s(serial, ["shell", "input", "tap", str(x), str(y)])
        time.sleep(0.2)
        return True
    return False


def press_key(serial: str, key: str) -> tuple[bool, str]:
    codes = {
        "media_play_pause": "85",
        "enter": "66",
    }
    code = codes.get(key.lower().replace(" ", "_"))
    if not code and key.isdigit():
        code = key
    if not code:
        return False, f"unknown key {key!r}"
    ok, out = _s(serial, ["shell", "input", "keyevent", code])
    return ok, out


def _wm_size(serial: str) -> tuple[int, int] | None:
    ok, out = _s(serial, ["shell", "wm", "size"])
    if not ok:
        return None
    m = re.search(r"(\d+)\s*x\s*(\d+)", out)
    if not m:
        return None
    return int(m.group(2)), int(m.group(1))


def swipe_up(serial: str) -> None:
    sz = _wm_size(serial)
    if not sz:
        _s(serial, ["shell", "input", "swipe", "300", "1500", "300", "400", "280"])
        return
    h, w = sz
    x = w // 2
    _s(serial, ["shell", "input", "swipe", str(x), str(int(h * 0.72)), str(x), str(int(h * 0.28)), "280"])


def swipe_down(serial: str) -> None:
    sz = _wm_size(serial)
    if not sz:
        _s(serial, ["shell", "input", "swipe", "300", "400", "300", "1500", "280"])
        return
    h, w = sz
    x = w // 2
    _s(serial, ["shell", "input", "swipe", str(x), str(int(h * 0.28)), str(x), str(int(h * 0.72)), "280"])


def swipe_left(serial: str) -> None:
    sz = _wm_size(serial)
    if not sz:
        _s(serial, ["shell", "input", "swipe", "800", "900", "200", "900", "220"])
        return
    h, w = sz
    y = h // 2
    _s(serial, ["shell", "input", "swipe", str(int(w * 0.8)), str(y), str(int(w * 0.2)), str(y), "220"])


def swipe_right(serial: str) -> None:
    sz = _wm_size(serial)
    if not sz:
        _s(serial, ["shell", "input", "swipe", "200", "900", "800", "900", "220"])
        return
    h, w = sz
    y = h // 2
    _s(serial, ["shell", "input", "swipe", str(int(w * 0.2)), str(y), str(int(w * 0.8)), str(y), "220"])


def open_url(serial: str, url: str) -> None:
    u = url.strip()
    if not u:
        return
    _s(
        serial,
        [
            "shell",
            "am",
            "start",
            "-a",
            "android.intent.action.VIEW",
            "-d",
            u,
            "-f",
            "0x10000000",
        ],
    )


def open_youtube(serial: str) -> None:
    _s(
        serial,
        [
            "shell",
            "monkey",
            "-p",
            YOUTUBE_PKG,
            "-c",
            "android.intent.category.LAUNCHER",
            "1",
        ],
    )


def open_youtube_search(serial: str, query: str) -> None:
    q = (query or "").strip()
    if not q:
        open_youtube(serial)
        return
    open_url(serial, "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q))


def open_youtube_video(serial: str, url_or_id: str) -> None:
    s = (url_or_id or "").strip()
    if not s:
        open_youtube(serial)
        return
    if s.startswith("http"):
        open_url(serial, s)
        return
    if re.fullmatch(r"[\w-]{6,}", s):
        open_url(serial, "https://www.youtube.com/watch?v=" + s)
        return
    open_url(serial, s)


def stop_app(serial: str, package: str) -> None:
    _s(serial, ["shell", "am", "force-stop", package])


def clear_app(serial: str, package: str) -> None:
    _s(serial, ["shell", "pm", "clear", package])


def start_app(serial: str, package: str) -> None:
    ok, out = _s(serial, ["shell", "cmd", "package", "resolve-activity", "--brief", package])
    if ok and "/" in (out or ""):
        line = out.strip().split()[-1]
        if "/" in line:
            _s(serial, ["shell", "am", "start", "-n", line])
            return
    _s(serial, ["shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"])


def take_screenshot_file(serial: str, path: str) -> bool:
    try:
        # Use raw subprocess call here (not _run) to avoid text decoding side effects.
        r = subprocess.run(
            [_adb_path(), "-s", serial, "exec-out", "screencap", "-p"],
            capture_output=True,
            timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if r.returncode != 0 or not r.stdout:
            # Fallback path for devices where exec-out screencap is blocked/empty.
            remote = "/sdcard/mmb_screenshot.png"
            ok, _ = _s(serial, ["shell", "screencap", "-p", remote])
            if not ok:
                return False
            pull = _run([_adb_path(), "-s", serial, "pull", remote, path], timeout=60)
            _s(serial, ["shell", "rm", "-f", remote])
            return pull.returncode == 0 and os.path.isfile(path) and os.path.getsize(path) > 0
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(r.stdout)
        return os.path.isfile(path) and os.path.getsize(path) > 0
    except Exception:
        return False


def install_apk(serial: str, apk_path: str) -> tuple[bool, str]:
    if not os.path.isfile(apk_path):
        return False, "apk not found"
    try:
        r = _run(
            [_adb_path(), "-s", serial, "install", "-r", apk_path],
            timeout=600,
        )
        msg = (r.stdout or r.stderr or "").strip()
        ok = r.returncode == 0 and "Success" in msg
        return ok, msg[-800:] if msg else ("ok" if ok else "install failed")
    except Exception as e:
        return False, str(e)


def uninstall_app(serial: str, package: str) -> tuple[bool, str]:
    ok, out = _s(serial, ["uninstall", package])
    return ok and "Success" in out, out


def wifi_enable(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "svc", "wifi", "enable"])


def wifi_disable(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "svc", "wifi", "disable"])


def mobile_data_enable(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "svc", "data", "enable"])


def mobile_data_disable(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "svc", "data", "disable"])


def airplane_mode_on(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "cmd", "connectivity", "airplane-mode", "enable"])


def airplane_mode_off(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "cmd", "connectivity", "airplane-mode", "disable"])


def enable_location(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "settings", "put", "secure", "location_providers_allowed", "+gps,+network"])


def disable_location(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "settings", "put", "secure", "location_providers_allowed", ""])


def set_stay_awake(serial: str, on: bool) -> None:
    """Set screen to stay on while charging (Android 11 and below)"""
    v = "7" if on else "0"
    try:
        ok, out = _s(serial, ["shell", "settings", "put", "global", "stay_on_while_plugged_in", v])
        if not ok and ("SecurityException" in out or "WRITE_SETTINGS" in out):
            pass  # Android 12+ restriction - silently ignore
    except Exception:
        pass  # Ignore errors


def set_screen_timeout(serial: str, ms: int) -> tuple[bool, str]:
    """Set screen timeout (Android 11 and below)"""
    try:
        ok, out = _s(serial, ["shell", "settings", "put", "system", "screen_off_timeout", str(int(ms))])
        if not ok and ("SecurityException" in out or "WRITE_SETTINGS" in out):
            return False, "Android 12+ security restriction - manual setting required"
        return ok, out
    except Exception as e:
        return False, str(e)


def _brightness_get(serial: str) -> int | None:
    ok, out = _s(serial, ["shell", "settings", "get", "system", "screen_brightness"])
    if not ok:
        return None
    try:
        return int((out or "").strip())
    except Exception:
        return None


def set_brightness(serial: str, value: int) -> tuple[bool, str]:
    """Try direct brightness set; fallback to quick-settings slider gesture."""
    v = max(1, min(255, int(value)))
    ok1, out1 = _s(serial, ["shell", "settings", "put", "system", "screen_brightness_mode", "0"])
    ok2, out2 = _s(serial, ["shell", "settings", "put", "system", "screen_brightness", str(v)])
    if ok1 and ok2:
        return True, f"brightness set {v}"
    txt = f"{out1} {out2}".lower()
    if "securityexception" in txt or "write_settings" in txt:
        # Android builds blocking WRITE_SETTINGS for shell: use gesture fallback.
        return _brightness_quick_settings_gesture(serial, increase=(v >= 128))
    return False, (out2 or out1 or "brightness set failed").strip()


def brightness_up(serial: str, step: int = 25) -> tuple[bool, str]:
    return _brightness_quick_settings_gesture(serial, increase=True)


def brightness_down(serial: str, step: int = 25) -> tuple[bool, str]:
    return _brightness_quick_settings_gesture(serial, increase=False)


def _brightness_quick_settings_gesture(serial: str, increase: bool) -> tuple[bool, str]:
    # Works on many ROMs where brightness slider is in expanded quick settings.
    _s(serial, ["shell", "cmd", "statusbar", "expand-settings"])
    time.sleep(0.35)
    # Some OEMs need a second drag from top to fully expand quick settings.
    sz = _wm_size(serial)
    if sz:
        h, w = sz
        _s(serial, ["shell", "input", "swipe", str(w // 2), str(int(h * 0.08)), str(w // 2), str(int(h * 0.45)), "220"])
    time.sleep(0.25)
    if not sz:
        _s(serial, ["shell", "cmd", "statusbar", "collapse"])
        return False, "wm size unavailable for brightness gesture"
    h, w = sz
    x_low = int(w * 0.22)
    x_high = int(w * 0.82)
    x1, x2 = (x_low, x_high) if increase else (x_high, x_low)
    # Try multiple possible slider heights (OEM skins place slider at different y).
    for y_ratio in (0.12, 0.16, 0.20, 0.24, 0.30):
        y = int(h * y_ratio)
        _s(serial, ["shell", "input", "swipe", str(x1), str(y), str(x2), str(y), "220"])
        time.sleep(0.08)
    time.sleep(0.2)
    _s(serial, ["shell", "cmd", "statusbar", "collapse"])
    return True, f"brightness {'up' if increase else 'down'} via quick settings"


def reboot(serial: str) -> None:
    _s(serial, ["reboot"])


def disable_battery_optimization(serial: str) -> None:
    """Open battery optimization settings (user must manually disable)"""
    try:
        _s(
            serial,
            ["shell", "am", "start", "-a", "android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS"],
        )
    except Exception:
        pass  # Ignore errors


def init_uiautomator2(serial: str) -> tuple[bool, str]:
    try:
        r = _run(
            [sys.executable, "-m", "uiautomator2", "init", "--serial", serial],
            timeout=300,
        )
        msg = (r.stdout or r.stderr or "").strip()
        return r.returncode == 0, msg[-1200:] if msg else "done"
    except Exception as e:
        return False, str(e)


def yt_skip_ads(serial: str) -> tuple[bool, str]:
    sz = _wm_size(serial)
    if not sz:
        return _s(serial, ["shell", "input", "tap", "1200", "80"])
    h, w = sz
    x, y = int(w * 0.88), int(h * 0.12)
    return _s(serial, ["shell", "input", "tap", str(x), str(y)])


def screen_pin(serial: str) -> tuple[bool, str]:
    # Primary API (some Android builds): lock current foreground task.
    ok, out = _s(serial, ["shell", "am", "task", "lock"])
    if ok and "Exception" not in (out or ""):
        return True, "locked current task"
    # Fallback behavior: open recents so user can pin manually.
    press_recent(serial)
    return False, (out or "task lock unsupported").strip()


def screen_unpin(serial: str) -> tuple[bool, str]:
    return _s(serial, ["shell", "am", "task", "lock", "stop"])


def run_adb(serial: str, *args: str) -> str:
    """Generic ADB command executor - returns output or raises exception"""
    ok, out = _s(serial, list(args))
    if not ok:
        raise Exception(f"ADB command failed: {out}")
    return out
