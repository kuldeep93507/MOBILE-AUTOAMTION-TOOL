"""
UIAutomator2 Controller - Fastest & Smartest ADB Alternative
Element-based control (no coordinates needed)
"""
from __future__ import annotations

import time
import uiautomator2 as u2
from typing import Optional


class U2Device:
    """Wrapper for uiautomator2 device with smart methods"""
    
    def __init__(self, serial: str):
        self.serial = serial
        self.device = None
        self.connected = False
    
    def connect(self) -> bool:
        """Connect to device (only once per session)"""
        if self.connected and self.device is not None:
            return True  # Already connected
        
        try:
            self.device = u2.connect(self.serial)
            self.connected = True
            print(f"[U2] connected {self.serial}")
            return True
        except Exception as e:
            print(f"[U2] connect failed {self.serial}: {e}")
            return False
    
    def ensure_connected(self) -> bool:
        """Ensure device is connected (fast check)"""
        # Only check once, then trust the connection
        if not self.connected:
            return self.connect()
        
        # If already connected, assume it's still good (avoid expensive checks)
        return True

    def _shell_text(self, command: str) -> str:
        """Run shell and normalize uiautomator2 return type to text."""
        try:
            result = self.device.shell(command)
            if isinstance(result, tuple):
                return (result[0] or "").strip()
            return str(result or "").strip()
        except Exception:
            return ""

    def is_screen_on(self) -> bool:
        """Best-effort screen state check."""
        try:
            info = self.device.info or {}
            if "screenOn" in info:
                return bool(info.get("screenOn"))
        except Exception:
            pass
        txt = self._shell_text("dumpsys power")
        if "Display Power: state=ON" in txt or "mWakefulness=Awake" in txt:
            return True
        if "Display Power: state=OFF" in txt or "mWakefulness=Asleep" in txt:
            return False
        return True

    def is_lockscreen_showing(self) -> bool:
        """Best-effort keyguard/lockscreen state detection."""
        txt = self._shell_text("dumpsys window policy")
        if not txt:
            return False
        markers = (
            "mShowingLockscreen=true",
            "isStatusBarKeyguard=true",
            "showinglockscreen=true",
            "keyguardshowing=true",
            "mDreamingLockscreen=true",
        )
        low = txt.lower()
        return any(m.lower() in low for m in markers)

    def lock_screen_safe(self) -> bool:
        """Lock only when screen is ON (avoid accidental wake on already-locked devices)."""
        try:
            if not self.ensure_connected():
                return False
            if self.is_screen_on():
                self.device.press("power")
            return True
        except Exception:
            return False
    
    def wake_and_unlock(self) -> bool:
        """Wake + swipe unlock with verification retries."""
        try:
            if not self.ensure_connected():
                return False
            if not self.is_screen_on():
                self.device.press("power")
                time.sleep(0.18)
            w, h = self.get_screen_size()
            fast = 0.03

            # Try multiple times because some lock screens need repeated gesture.
            for _ in range(3):
                try:
                    self.device.swipe_ext("up", scale=0.97)
                except Exception:
                    self.device.swipe(w // 2, int(h * 0.93), w // 2, int(h * 0.06), fast)
                time.sleep(0.06)
                try:
                    self.device.swipe_ext("up", scale=0.80)
                except Exception:
                    self.device.swipe(w // 2, int(h * 0.88), w // 2, int(h * 0.10), fast)
                time.sleep(0.07)
                if not self.is_lockscreen_showing():
                    return True

            # Final fallback: wake menu key can dismiss simple lock overlays.
            try:
                self.device.press("menu")
            except Exception:
                pass
            return not self.is_lockscreen_showing()
        except Exception as e:
            print(f"Wake/unlock failed: {e}")
            return False
    
    def press_home(self) -> bool:
        """Press home button"""
        try:
            if not self.ensure_connected():
                return False
            self.device.press("home")
            return True
        except Exception:
            return False
    
    def press_back(self) -> bool:
        """Press back button"""
        try:
            if not self.ensure_connected():
                return False
            self.device.press("back")
            return True
        except Exception:
            return False
    
    def swipe_up(self) -> bool:
        """Swipe up"""
        try:
            if not self.ensure_connected():
                return False
            self.device.swipe_ext("up")
            return True
        except Exception:
            return False
    
    def swipe_down(self) -> bool:
        """Swipe down"""
        try:
            if not self.ensure_connected():
                return False
            self.device.swipe_ext("down")
            return True
        except Exception:
            return False
    
    def swipe_left(self) -> bool:
        """Swipe left (full-screen gesture; DPAD does not work on most phones)."""
        try:
            if not self.ensure_connected():
                return False
            try:
                self.device.swipe_ext("left")
                return True
            except Exception:
                pass
            w, h = self.get_screen_size()
            y = int(h * 0.5)
            self.device.swipe(int(w * 0.85), y, int(w * 0.15), y, 0.15)
            return True
        except Exception:
            return False
    
    def swipe_right(self) -> bool:
        """Swipe right"""
        try:
            if not self.ensure_connected():
                return False
            try:
                self.device.swipe_ext("right")
                return True
            except Exception:
                pass
            w, h = self.get_screen_size()
            y = int(h * 0.5)
            self.device.swipe(int(w * 0.15), y, int(w * 0.85), y, 0.15)
            return True
        except Exception:
            return False
    
    def tap(self, x: int, y: int) -> bool:
        """Tap at coordinates"""
        try:
            if not self.ensure_connected():
                return False
            self.device.click(x, y)
            return True
        except Exception:
            return False
    
    def tap_element(self, text: str = None, resourceId: str = None, className: str = None) -> bool:
        """Smart tap - find element by text/resourceId/className and click"""
        try:
            if not self.ensure_connected():
                return False
            
            if text:
                elem = self.device(text=text)
            elif resourceId:
                elem = self.device(resourceId=resourceId)
            elif className:
                elem = self.device(className=className)
            else:
                return False
            
            if elem.exists:
                elem.click()
                return True
            return False
        except Exception as e:
            print(f"Tap element failed: {e}")
            return False
    
    def input_text(self, text: str) -> bool:
        """Input text"""
        try:
            if not self.ensure_connected():
                return False
            self.device.send_keys(text)
            return True
        except Exception:
            return False
    
    def get_battery(self) -> Optional[int]:
        """Get battery percentage"""
        try:
            if not self.ensure_connected():
                return None
            # Use ADB shell for battery (faster than uiautomator2)
            output = self.device.shell('dumpsys battery | grep level')
            if 'level' in output:
                level = int(output.split(':')[1].strip())
                return level
        except Exception:
            pass
        return None
    
    def get_screen_size(self) -> tuple:
        """Get screen dimensions"""
        try:
            if not self.ensure_connected():
                return (1080, 1920)
            info = self.device.info
            return info.get('displayWidth', 1080), info.get('displayHeight', 1920)
        except Exception:
            return (1080, 1920)
    
    def open_app(self, package: str) -> bool:
        """Open app by package name"""
        try:
            if not self.ensure_connected():
                return False
            self.device.app_start(package)
            return True
        except Exception:
            return False
    
    def open_youtube(self) -> bool:
        """Open YouTube app"""
        return self.open_app('com.google.android.youtube')
    
    def volume_up(self) -> bool:
        """Volume up"""
        try:
            if not self.ensure_connected():
                return False
            self.device.press("volume-up")
            return True
        except Exception:
            return False
    
    def volume_down(self) -> bool:
        """Volume down"""
        try:
            if not self.ensure_connected():
                return False
            self.device.press("volume-down")
            return True
        except Exception:
            return False
    
    def mute(self) -> bool:
        """Toggle mute"""
        try:
            if not self.ensure_connected():
                return False
            self.device.press("mute")
            return True
        except Exception:
            return False
    
    def open_notifications(self) -> bool:
        """Open notification panel"""
        try:
            if not self.ensure_connected():
                return False
            self.device.open_notification()
            return True
        except Exception:
            return False
    
    def close_notifications(self) -> bool:
        """Close notification panel"""
        try:
            if not self.ensure_connected():
                return False
                # Press back to close
            self.device.press("back")
            return True
        except Exception:
            return False
    
    def clear_recents(self) -> bool:
        """Clear recent apps"""
        try:
            if not self.ensure_connected():
                return False
            # Open recents
            self.device.press("recent")
            time.sleep(0.1)  # Reduced from 0.3
            # Swipe away all
            for _ in range(4):
                self.device.swipe_ext("up", scale=0.6)
                time.sleep(0.1)  # Reduced from 0.2
            return True
        except Exception:
            return False
    
    def take_screenshot(self, path: str) -> bool:
        """Take screenshot"""
        try:
            if not self.ensure_connected():
                return False
            self.device.screenshot(path)
            return True
        except Exception:
            return False
    
    def wait_for_element(self, text: str = None, timeout: float = 10.0) -> bool:
        """Wait for element to appear"""
        try:
            if not self.ensure_connected():
                return False
            
            if text:
                return self.device(text=text).wait(timeout=timeout)
            return False
        except Exception:
            return False
    
    def get_page_source(self) -> str:
        """Get XML page source (for debugging)"""
        try:
            if not self.ensure_connected():
                return ""
            return self.device.dump_hierarchy()
        except Exception:
            return ""


# Device cache (reuse connections)
_device_cache = {}

def get_device(serial: str) -> U2Device:
    """Get or create device instance"""
    if serial not in _device_cache:
        _device_cache[serial] = U2Device(serial)
    return _device_cache[serial]


def connect_all_devices(serials: list) -> dict:
    """Connect to multiple devices"""
    devices = {}
    for serial in serials:
        dev = get_device(serial)
        if dev.connect():
            devices[serial] = dev
    return devices
