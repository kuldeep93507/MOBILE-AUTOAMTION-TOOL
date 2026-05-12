"""
Fast ADB Controller using pure-python-adb (ppadb)
10x faster than subprocess, no process overhead
"""
from __future__ import annotations

import time
import re
from typing import Any, Optional
from ppadb.client import Client as ADBClient

# Global ADB client (singleton)
_adb_client: Optional[ADBClient] = None

def get_adb_client() -> ADBClient:
    """Get or create ADB client"""
    global _adb_client
    if _adb_client is None:
        _adb_client = ADBClient(host='127.0.0.1', port=5037)
        # Check if ADB server is running
        try:
            _adb_client.version()
        except RuntimeError:
            # ADB server not running, try to start it
            import subprocess
            subprocess.run(['adb', 'start-server'], capture_output=True)
            _adb_client = ADBClient(host='127.0.0.1', port=5037)
    return _adb_client


def connect_device(host: str, port: int = 5555) -> bool:
    """Connect to device via TCP/IP"""
    try:
        client = get_adb_client()
        client.remote_connect(host, port)
        return True
    except Exception as e:
        print(f"Connection failed: {e}")
        return False


def disconnect_device(host: str, port: int = 5555) -> bool:
    """Disconnect device"""
    try:
        client = get_adb_client()
        client.remote_disconnect(host, port)
        return True
    except Exception:
        return False


def get_devices() -> list[dict[str, Any]]:
    """Get list of connected devices (FAST)"""
    try:
        client = get_adb_client()
        devices = client.devices()
        result = []
        
        for device in devices:
            serial = device.serial
            # Get device properties
            try:
                model = device.shell('getprop ro.product.model').strip()
                battery = get_battery_fast(device)
                result.append({
                    'serial': serial,
                    'model': model or 'Unknown',
                    'battery': battery,
                    'state': 'device',
                    'online': True
                })
            except Exception:
                result.append({
                    'serial': serial,
                    'model': 'Unknown',
                    'battery': None,
                    'state': 'device',
                    'online': True
                })
        
        return result
    except Exception as e:
        print(f"Get devices failed: {e}")
        return []


def get_battery_fast(device) -> Optional[int]:
    """Get battery percentage (FAST)"""
    try:
        output = device.shell('dumpsys battery | grep level')
        match = re.search(r'level: (\d+)', output)
        if match:
            return int(match.group(1))
    except Exception:
        pass
    return None


def wake_and_unlock(serial: str) -> bool:
    """Wake screen and swipe unlock"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if not device:
            return False
        
        # 1. Wake screen
        device.shell('input keyevent 224')
        time.sleep(0.5)
        
        # 2. Swipe up to unlock
        device.shell('input swipe 500 1500 500 500 300')
        time.sleep(0.3)
        
        return True
    except Exception as e:
        print(f"Wake/unlock failed: {e}")
        return False


def press_home(serial: str) -> bool:
    """Press home button"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input keyevent 3')
            return True
    except Exception:
        pass
    return False


def press_back(serial: str) -> bool:
    """Press back button"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input keyevent 4')
            return True
    except Exception:
        pass
    return False


def swipe_up(serial: str) -> bool:
    """Swipe up"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input swipe 500 1200 500 400 300')
            return True
    except Exception:
        pass
    return False


def swipe_down(serial: str) -> bool:
    """Swipe down"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input swipe 500 400 500 1200 300')
            return True
    except Exception:
        pass
    return False


def swipe_left(serial: str) -> bool:
    """Swipe left"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input swipe 900 900 200 900 300')
            return True
    except Exception:
        pass
    return False


def swipe_right(serial: str) -> bool:
    """Swipe right"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input swipe 200 900 900 900 300')
            return True
    except Exception:
        pass
    return False


def tap_screen(serial: str, x: int, y: int) -> bool:
    """Tap at coordinates"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell(f'input tap {x} {y}')
            return True
    except Exception:
        pass
    return False


def input_text(serial: str, text: str) -> bool:
    """Input text"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            # Escape special characters
            safe_text = text.replace(' ', '%s').replace('&', '\\&').replace('(', '\\(').replace(')', '\\)')
            device.shell(f'input text "{safe_text}"')
            return True
    except Exception:
        pass
    return False


def open_url(serial: str, url: str) -> bool:
    """Open URL in browser"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell(f'am start -a android.intent.action.VIEW -d "{url}"')
            return True
    except Exception:
        pass
    return False


def open_youtube(serial: str) -> bool:
    """Open YouTube app"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('monkey -p com.google.android.youtube -c android.intent.category.LAUNCHER 1')
            return True
    except Exception:
        pass
    return False


def volume_up(serial: str) -> bool:
    """Volume up"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input keyevent 24')
            return True
    except Exception:
        pass
    return False


def volume_down(serial: str) -> bool:
    """Volume down"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input keyevent 25')
            return True
    except Exception:
        pass
    return False


def mute_toggle(serial: str) -> bool:
    """Toggle mute"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('input keyevent 164')
            return True
    except Exception:
        pass
    return False


def open_notifications(serial: str) -> bool:
    """Open notification panel"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('cmd statusbar expand-notifications')
            return True
    except Exception:
        pass
    return False


def close_notifications(serial: str) -> bool:
    """Close notification panel"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('cmd statusbar collapse')
            return True
    except Exception:
        pass
    return False


def clear_recents(serial: str) -> bool:
    """Clear recent apps"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            # Open recents
            device.shell('input keyevent 187')
            time.sleep(0.3)
            # Swipe away apps
            for _ in range(4):
                device.shell('input swipe 500 1600 500 400 220')
                time.sleep(0.2)
            return True
    except Exception:
        pass
    return False


def enable_tcpip(serial: str, port: int = 5555) -> bool:
    """Enable TCP/IP mode"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell(f'tcpip {port}')
            return True
    except Exception:
        pass
    return False


def enable_wifi(serial: str) -> bool:
    """Enable WiFi"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('svc wifi enable')
            return True
    except Exception:
        pass
    return False


def disable_wifi(serial: str) -> bool:
    """Disable WiFi"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('svc wifi disable')
            return True
    except Exception:
        pass
    return False


def enable_airplane_mode(serial: str) -> bool:
    """Enable airplane mode"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('cmd connectivity airplane-mode enable')
            return True
    except Exception:
        pass
    return False


def disable_airplane_mode(serial: str) -> bool:
    """Disable airplane mode"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.shell('cmd connectivity airplane-mode disable')
            return True
    except Exception:
        pass
    return False


def get_screen_size(serial: str) -> tuple[int, int]:
    """Get screen dimensions"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            output = device.shell('wm size')
            match = re.search(r'(\d+)x(\d+)', output)
            if match:
                return int(match.group(1)), int(match.group(2))
    except Exception:
        pass
    return 1080, 1920  # Default


def install_apk(serial: str, apk_path: str) -> bool:
    """Install APK"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            result = device.install(apk_path)
            return result
    except Exception:
        pass
    return False


def uninstall_app(serial: str, package: str) -> bool:
    """Uninstall app"""
    try:
        client = get_adb_client()
        device = client.device(serial)
        if device:
            device.uninstall(package)
            return True
    except Exception:
        pass
    return False
