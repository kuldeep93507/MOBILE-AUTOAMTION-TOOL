"""
Device Settings - Device configuration and management
"""

import json
import os
import copy
import tempfile
import threading
from typing import Dict, Optional


class DeviceSettings:
    """Manage device configurations"""
    
    def __init__(self, config_file: str = "device_configs.json"):
        self.config_file = config_file
        self._lock = threading.RLock()
        self.configs: Dict[str, dict] = self._load_configs()
    
    def _load_configs(self) -> dict:
        """Load device configurations from file"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        return {}
    
    def _save_configs(self):
        """Save device configurations to file"""
        directory = os.path.dirname(os.path.abspath(self.config_file)) or "."
        os.makedirs(directory, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix="device_cfg_", suffix=".json", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.configs, f, indent=2, ensure_ascii=False)
            os.replace(temp_path, self.config_file)
        except Exception:
            try:
                os.remove(temp_path)
            except OSError:
                pass
            raise
    
    def get_config(self, serial: str) -> Optional[dict]:
        """Get configuration for specific device"""
        return self.configs.get(serial)
    
    def set_config(self, serial: str, config: dict):
        """Set configuration for specific device"""
        with self._lock:
            self.configs[serial] = config
            self._save_configs()
    
    def update_config(self, serial: str, updates: dict):
        """Update specific config values"""
        with self._lock:
            if serial not in self.configs:
                self.configs[serial] = {}
            self.configs[serial].update(updates)
            self._save_configs()
    
    def delete_config(self, serial: str):
        """Delete device configuration"""
        with self._lock:
            if serial in self.configs:
                del self.configs[serial]
                self._save_configs()
    
    def get_all_configs(self) -> dict:
        """Get all device configurations"""
        with self._lock:
            return copy.deepcopy(self.configs)
    
    def set_proxy(self, serial: str, proxy: str):
        """Set proxy for device"""
        self.update_config(serial, {"proxy": proxy})
    
    def get_proxy(self, serial: str) -> Optional[str]:
        """Get proxy for device"""
        config = self.get_config(serial)
        return config.get("proxy") if config else None
    
    def set_schedule(self, serial: str, schedule: dict):
        """Set device schedule"""
        self.update_config(serial, {"schedule": schedule})
    
    def get_schedule(self, serial: str) -> Optional[dict]:
        """Get device schedule"""
        config = self.get_config(serial)
        return config.get("schedule") if config else None
    
    def set_youtube_settings(self, serial: str, settings: dict):
        """Set YouTube automation settings"""
        self.update_config(serial, {"youtube": settings})
    
    def get_youtube_settings(self, serial: str) -> Optional[dict]:
        """Get YouTube automation settings"""
        config = self.get_config(serial)
        return config.get("youtube") if config else None
    
    def set_adsense_settings(self, serial: str, settings: dict):
        """Set AdSense automation settings"""
        self.update_config(serial, {"adsense": settings})
    
    def get_adsense_settings(self, serial: str) -> Optional[dict]:
        """Get AdSense automation settings"""
        config = self.get_config(serial)
        return config.get("adsense") if config else None
    
    def export_configs(self, output_file: str):
        """Export all configurations to file"""
        with self._lock:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(self.configs, f, indent=2, ensure_ascii=False)
    
    def import_configs(self, input_file: str):
        """Import configurations from file"""
        with open(input_file, "r", encoding="utf-8") as f:
            imported = json.load(f)
        if not isinstance(imported, dict):
            raise ValueError("Imported configuration must be a JSON object")
        with self._lock:
            self.configs.update(imported)
            self._save_configs()
    
    def reset_all(self):
        """Reset all configurations"""
        with self._lock:
            self.configs = {}
            self._save_configs()
