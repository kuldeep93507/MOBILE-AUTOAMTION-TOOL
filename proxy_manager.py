"""
Proxy Manager Module - GOD MODE
SmartProxy integration with per-device proxy rotation

Features:
- SmartProxy API integration
- Proxy rotation per device
- Session management
- IP verification
- Health checking
- Auto-switch on failure

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import aiohttp
import random
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta


# ============================================================
# Configuration
# ============================================================

@dataclass
class ProxyConfig:
    """Proxy configuration"""
    
    # SmartProxy settings
    smartproxy_host: str = "gate.smartproxy.com"
    smartproxy_port: int = 7000
    username: str = ""  # Format: username-session-session_duration-area-US
    password: str = ""
    
    # Session settings
    session_duration: int = 10  # minutes
    max_session_time: int = 600  # seconds (10 min)
    
    # Rotation settings
    rotation_interval: int = 600  # Rotate every 10 minutes
    auto_rotate_on_failure: bool = True
    
    # Verification settings
    ip_check_url: str = "https://api.ipify.org?format=json"
    verification_timeout: float = 10.0
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 2.0


@dataclass
class DeviceProxy:
    """Proxy assignment for a device"""
    device_serial: str
    proxy_host: str
    proxy_port: int
    username: str
    password: str
    session_id: str
    assigned_at: datetime = field(default_factory=datetime.now)
    last_rotated: datetime = field(default_factory=datetime.now)
    ip_address: Optional[str] = None
    is_active: bool = True
    failure_count: int = 0


# ============================================================
# Proxy Manager
# ============================================================

class ProxyManager:
    """
    Manages proxies for all devices
    Handles rotation, verification, and health checking
    """
    
    def __init__(self, config: ProxyConfig = None):
        self.config = config or ProxyConfig()
        self.device_proxies: Dict[str, DeviceProxy] = {}
        self.session = None
    
    async def initialize(self):
        """Initialize HTTP session"""
        self.session = aiohttp.ClientSession()
        print("✅ Proxy Manager initialized")
    
    async def close(self):
        """Close HTTP session"""
        if self.session:
            await self.session.close()
            print("✅ Proxy Manager closed")
    
    def generate_session_id(self) -> str:
        """
        Generate unique session ID
        Format: session-{random}-{timestamp}
        """
        import uuid
        random_id = str(uuid.uuid4())[:8]
        timestamp = int(datetime.now().timestamp())
        return f"session-{random_id}-{timestamp}"
    
    def format_username(self, session_id: str, area: str = "US") -> str:
        """
        Format SmartProxy username
        Format: username-session-{session_id}-{session_duration}-area-{area}
        """
        base_username = self.config.username.split("-")[0] if "-" in self.config.username else self.config.username
        return f"{base_username}-session-{session_id}-{self.config.session_duration}-area-{area}"
    
    async def assign_proxy_to_device(self, device_serial: str, 
                                    area: str = "US") -> DeviceProxy:
        """
        Assign unique proxy to device
        
        Args:
            device_serial: Device serial number
            area: Geographic area (US, GB, etc.)
            
        Returns:
            DeviceProxy object
        """
        try:
            # Generate new session
            session_id = self.generate_session_id()
            username = self.format_username(session_id, area)
            
            # Create proxy assignment
            device_proxy = DeviceProxy(
                device_serial=device_serial,
                proxy_host=self.config.smartproxy_host,
                proxy_port=self.config.smartproxy_port,
                username=username,
                password=self.config.password,
                session_id=session_id,
                ip_address=None,
                is_active=True
            )
            
            # Store assignment
            self.device_proxies[device_serial] = device_proxy
            
            # Verify IP
            ip = await self.verify_proxy_ip(device_proxy)
            if ip:
                device_proxy.ip_address = ip
            
            print(f"✅ Proxy assigned to {device_serial}: {username}")
            return device_proxy
            
        except Exception as e:
            print(f"❌ Proxy assignment failed for {device_serial}: {e}")
            return None
    
    async def rotate_proxy(self, device_serial: str, area: str = "US") -> bool:
        """
        Rotate proxy for device (get new IP)
        
        Args:
            device_serial: Device serial
            area: Geographic area
            
        Returns:
            True if successful
        """
        try:
            print(f"🔄 Rotating proxy for {device_serial}...")
            
            # Remove old proxy
            if device_serial in self.device_proxies:
                old_proxy = self.device_proxies[device_serial]
                old_proxy.is_active = False
            
            # Assign new proxy
            new_proxy = await self.assign_proxy_to_device(device_serial, area)
            
            if new_proxy:
                print(f"✅ Proxy rotated for {device_serial}")
                print(f"   New IP: {new_proxy.ip_address}")
                return True
            else:
                print(f"❌ Proxy rotation failed for {device_serial}")
                return False
                
        except Exception as e:
            print(f"❌ Proxy rotation error: {e}")
            return False
    
    async def rotate_all_proxies(self, area: str = "US") -> Dict[str, bool]:
        """
        Rotate proxies for all devices
        
        Args:
            area: Geographic area
            
        Returns:
            Dictionary of device -> success
        """
        results = {}
        
        for device_serial in list(self.device_proxies.keys()):
            success = await self.rotate_proxy(device_serial, area)
            results[device_serial] = success
        
        return results
    
    async def verify_proxy_ip(self, device_proxy: DeviceProxy) -> Optional[str]:
        """
        Verify proxy IP by making request through proxy
        
        Args:
            device_proxy: Device proxy object
            
        Returns:
            IP address or None
        """
        try:
            auth = aiohttp.BasicAuth(
                login=device_proxy.username,
                password=device_proxy.password
            )
            
            proxy_url = f"http://{device_proxy.proxy_host}:{device_proxy.proxy_port}"
            
            async with self.session.get(
                self.config.ip_check_url,
                proxy=proxy_url,
                proxy_auth=auth,
                timeout=self.config.verification_timeout
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    ip = data.get('ip')
                    print(f"✅ Proxy IP verified: {ip}")
                    return ip
                
        except Exception as e:
            print(f"❌ IP verification failed: {e}")
            return None
    
    async def check_proxy_health(self, device_serial: str) -> bool:
        """
        Check if proxy is working
        
        Args:
            device_serial: Device serial
            
        Returns:
            True if healthy
        """
        try:
            if device_serial not in self.device_proxies:
                return False
            
            device_proxy = self.device_proxies[device_serial]
            
            # Try to verify IP
            ip = await self.verify_proxy_ip(device_proxy)
            
            if ip:
                device_proxy.failure_count = 0
                return True
            else:
                device_proxy.failure_count += 1
                
                # Auto-rotate on failure
                if (device_proxy.failure_count >= self.config.max_retries and 
                    self.config.auto_rotate_on_failure):
                    print(f"⚠️ Proxy unhealthy, rotating...")
                    await self.rotate_proxy(device_serial)
                
                return False
                
        except Exception as e:
            print(f"❌ Health check failed: {e}")
            return False
    
    async def auto_rotate_check(self) -> Dict[str, bool]:
        """
        Check all proxies and rotate if needed
        
        Returns:
            Dictionary of device -> rotated
        """
        rotated = {}
        
        for device_serial, device_proxy in self.device_proxies.items():
            # Check if session expired
            session_age = (datetime.now() - device_proxy.last_rotated).total_seconds()
            
            if session_age >= self.config.max_session_time:
                print(f"⏰ Session expired for {device_serial}, rotating...")
                success = await self.rotate_proxy(device_serial)
                rotated[device_serial] = success
        
        return rotated
    
    def get_proxy_for_device(self, device_serial: str) -> Optional[DeviceProxy]:
        """
        Get proxy assignment for device
        
        Args:
            device_serial: Device serial
            
        Returns:
            DeviceProxy or None
        """
        return self.device_proxies.get(device_serial)
    
    def get_all_proxy_assignments(self) -> List[DeviceProxy]:
        """
        Get all proxy assignments
        
        Returns:
            List of DeviceProxy objects
        """
        return list(self.device_proxies.values())
    
    async def apply_proxy_to_device(self, device_serial: str) -> bool:
        """
        Apply proxy settings to Android device
        
        Args:
            device_serial: Device serial
            
        Returns:
            True if successful
        """
        try:
            device_proxy = self.get_proxy_for_device(device_serial)
            if not device_proxy:
                print(f"❌ No proxy assigned to {device_serial}")
                return False
            
            print(f"🔧 Applying proxy to {device_serial}...")
            
            # Get device object (need to pass from outside)
            # This is a placeholder - actual implementation depends on your device manager
            
            # For SuperProxy app:
            # - Send broadcast intent with proxy settings
            # - Or use ADB to configure WiFi proxy
            
            # SuperProxy / Wi‑Fi proxy via ADB is device-specific — not implemented here.
            _ = (
                f"{device_proxy.username}:{device_proxy.password}"
                f"@{device_proxy.proxy_host}:{device_proxy.proxy_port}"
            )
            print(
                f"⚠️ apply_proxy_to_device: not implemented — device still has no proxy applied. "
                f"Would use host {device_proxy.proxy_host}:{device_proxy.proxy_port} (IP: {device_proxy.ip_address})."
            )
            return False
            
        except Exception as e:
            print(f"❌ Apply proxy failed: {e}")
            return False


# ============================================================
# Proxy Health Monitor
# ============================================================

class ProxyHealthMonitor:
    """
    Monitors proxy health and auto-rotates
    Runs in background
    """
    
    def __init__(self, proxy_manager: ProxyManager):
        self.proxy_manager = proxy_manager
        self.is_running = False
    
    async def start_monitoring(self, check_interval: int = 60):
        """
        Start background monitoring
        
        Args:
            check_interval: Check interval in seconds
        """
        self.is_running = True
        print("🔍 Starting proxy health monitor...")
        
        while self.is_running:
            try:
                # Check all proxies
                rotated = await self.proxy_manager.auto_rotate_check()
                
                if rotated:
                    print(f"🔄 Rotated {len(rotated)} proxies")
                
                # Wait for next check
                await asyncio.sleep(check_interval)
                
            except Exception as e:
                print(f"❌ Health monitor error: {e}")
                await asyncio.sleep(check_interval)
    
    def stop_monitoring(self):
        """Stop background monitoring"""
        self.is_running = False
        print("⏹️ Proxy health monitor stopped")


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of proxy management"""
    
    print("🎯 Proxy Manager Module - Example")
    print("="*50)
    
    # Create config
    config = ProxyConfig(
        username="user123",
        password="pass456"
    )
    
    # Create manager
    manager = ProxyManager(config)
    await manager.initialize()
    
    # Assign proxy to device
    device_proxy = await manager.assign_proxy_to_device("device123", "US")
    
    if device_proxy:
        print(f"\n✅ Proxy assigned!")
        print(f"   Device: {device_proxy.device_serial}")
        print(f"   Session: {device_proxy.session_id}")
        print(f"   IP: {device_proxy.ip_address}")
    
    await manager.close()


if __name__ == "__main__":
    asyncio.run(example_usage())
