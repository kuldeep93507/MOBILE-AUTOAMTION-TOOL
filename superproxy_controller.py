"""
Super Proxy Controller - Proxy management for devices
"""

import time
import threading
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor

import adb_controller as adb


class ProxyController:
    """Manage proxies for mobile devices"""
    
    def __init__(self):
        self.proxy_configs: Dict[str, str] = {}  # serial -> proxy
        self._lock = threading.RLock()

    @staticmethod
    def _max_workers(count: int) -> int:
        return max(1, min(10, int(count or 0)))
    
    def set_proxy(self, serials: List[str], proxy: str):
        """Set proxy on devices (format: host:port or user:pass@host:port)"""
        if not self.validate_proxy_format(proxy):
            raise ValueError(f"Invalid proxy format: {proxy}")
        
        def set_on_device(serial):
            try:
                # Set global proxy via ADB
                adb.run_adb(serial, "shell", "settings", "put", "global",
                           "http_proxy", proxy)
                
                # Store config
                with self._lock:
                    self.proxy_configs[serial] = proxy
                
                return f"Proxy set: {proxy}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=self._max_workers(len(serials))) as executor:
            list(executor.map(set_on_device, serials))
    
    def remove_proxy(self, serials: List[str]):
        """Remove proxy from devices"""
        
        def remove_on_device(serial):
            try:
                adb.run_adb(serial, "shell", "settings", "put", "global",
                           "http_proxy", ":0")
                
                # Remove from config
                with self._lock:
                    if serial in self.proxy_configs:
                        del self.proxy_configs[serial]
                
                return "Proxy removed"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=self._max_workers(len(serials))) as executor:
            list(executor.map(remove_on_device, serials))
    
    def set_wifi_proxy(self, serials: List[str], proxy: str, ssid: str):
        """Set WiFi-specific proxy"""
        
        def set_wifi_proxy(serial):
            try:
                # Get current WiFi config
                adb.run_adb(serial, "shell", "cmd", "wifi", "list-networks")
                
                # Set proxy for specific SSID
                adb.run_adb(serial, "shell", "cmd", "wifi", "set-proxy",
                           ssid, proxy)
                
                return f"WiFi proxy set for {ssid}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=self._max_workers(len(serials))) as executor:
            list(executor.map(set_wifi_proxy, serials))
    
    def test_proxy(self, serial: str, test_url: str = "https://www.google.com") -> bool:
        """Test if proxy is working"""
        try:
            # Try to curl through proxy
            with self._lock:
                proxy = self.proxy_configs.get(serial, "")
            if not proxy:
                return False
            result = adb.run_adb(serial, "shell", "curl", "-x",
                                proxy,
                                test_url, "--connect-timeout", "10")
            
            return "200" in result or "OK" in result
        except Exception:
            return False
    
    def get_proxy_ip(self, serial: str) -> Optional[str]:
        """Get current proxy IP"""
        with self._lock:
            return self.proxy_configs.get(serial)
    
    def rotate_proxy(self, serial: str, new_proxy: str):
        """Rotate to new proxy"""
        self.set_proxy([serial], new_proxy)
    
    def set_proxy_per_device(self, device_proxies: Dict[str, str]):
        """Set different proxy for each device"""
        def set_proxy(serial, proxy):
            self.set_proxy([serial], proxy)
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for serial, proxy in device_proxies.items():
                futures.append(executor.submit(set_proxy, serial, proxy))
            
            for future in futures:
                future.result()
    
    def clear_all_proxies(self):
        """Clear all proxy configurations"""
        with self._lock:
            self.proxy_configs.clear()
    
    def get_proxy_status(self) -> Dict[str, str]:
        """Get proxy status for all devices"""
        with self._lock:
            return self.proxy_configs.copy()
    
    def validate_proxy_format(self, proxy: str) -> bool:
        """Validate proxy format"""
        if not proxy or ":" not in proxy:
            return False
        # supports host:port or user:pass@host:port
        host_port = proxy.rsplit("@", 1)[-1]
        parts = host_port.split(":")
        if len(parts) != 2 or not parts[0].strip():
            return False
        try:
            port = int(parts[1])
            return 1 <= port <= 65535
        except Exception:
            return False
    
    def bulk_test_proxies(self, serials: List[str]) -> Dict[str, bool]:
        """Test proxies on all devices"""
        results = {}
        
        def test(serial):
            results[serial] = self.test_proxy(serial)
        
        with ThreadPoolExecutor(max_workers=self._max_workers(len(serials))) as executor:
            list(executor.map(test, serials))
        
        return results
