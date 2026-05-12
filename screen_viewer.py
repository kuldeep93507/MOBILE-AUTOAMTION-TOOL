"""
Screen Viewer - Screen mirroring for mobile devices
"""

import subprocess
import sys
import os
import shutil
from typing import Optional


class ScreenViewer:
    """View mobile device screen on desktop"""
    
    def __init__(self):
        self.current_viewer: Optional[subprocess.Popen] = None
    
    def _scrcpy_path(self) -> str:
        env = (os.environ.get("SCRCPY_PATH") or "").strip().strip('"')
        if env and os.path.isfile(env):
            return env
        p = shutil.which("scrcpy")
        if p:
            return p
        base = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(base, "tools", "scrcpy-win64-v3.3.4", "scrcpy.exe"),
            os.path.join(base, "tools", "scrcpy-win64-v3.3.4", "scrcpy-win64-v3.3.4", "scrcpy.exe"),
            r"C:\scrcpy\scrcpy.exe",
            r"C:\Program Files\scrcpy\scrcpy.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        return ""
    
    def start_scrcpy(self, serial: str, window_title: str = None):
        """Start scrcpy screen mirroring"""
        try:
            scrcpy_bin = self._scrcpy_path()
            if not scrcpy_bin:
                print("Error starting scrcpy: scrcpy executable not found")
                return False
            cmd = [scrcpy_bin, "-s", serial]
            
            if window_title:
                cmd.extend(["--window-title", window_title])
            
            # Additional scrcpy options
            cmd.extend([
                "--max-size", "800",
                "--video-bit-rate", "2M",
                "--max-fps", "15",
            ])
            
            self.current_viewer = subprocess.Popen(cmd)
            return True
        except Exception as e:
            print(f"Error starting scrcpy: {str(e)}")
            return False
    
    def stop_scrcpy(self):
        """Stop scrcpy viewer"""
        if self.current_viewer:
            self.current_viewer.terminate()
            self.current_viewer = None
    
    def take_screenshot(self, serial: str, output_path: str = "screenshot.png"):
        """Take screenshot of device"""
        try:
            # Capture screenshot on device
            subprocess.run(["adb", "-s", serial, "shell", "screencap", "-p", "/sdcard/screen.png"],
                          check=True, capture_output=True)
            
            # Pull to local
            subprocess.run(["adb", "-s", serial, "pull", "/sdcard/screen.png", output_path],
                          check=True, capture_output=True)
            
            return output_path
        except Exception as e:
            print(f"Error taking screenshot: {str(e)}")
            return None
    
    def start_vysor(self, serial: str):
        """Start Vysor (alternative to scrcpy)"""
        try:
            cmd = ["vysor", "--view", serial]
            self.current_viewer = subprocess.Popen(cmd)
            return True
        except Exception as e:
            print(f"Error starting Vysor: {str(e)}")
            return False
    
    def record_screen(self, serial: str, output_path: str = "recording.mp4", duration: int = 60):
        """Record device screen"""
        try:
            # Start screen recording on device
            subprocess.run(["adb", "-s", serial, "shell", "screenrecord",
                           "--time-limit", str(duration),
                           "/sdcard/recording.mp4"],
                          timeout=duration + 10)
            
            # Pull recording to local
            subprocess.run(["adb", "-s", serial, "pull", "/sdcard/recording.mp4", output_path])
            
            return output_path
        except Exception as e:
            print(f"Error recording screen: {str(e)}")
            return None
