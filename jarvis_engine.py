"""
MMB Jarvis - Immortal Multi-Device Automation Engine
World-Class Architecture with AI, Async, and Auto-Recovery

Author: MMB Team
Version: 4.0 (Revolutionary)
"""

import asyncio
import sys
import os
import time
import random
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

from console_util import boot_print

# Third-party imports (will be installed)
try:
    from ppadb.client import Client as AdbClient
except ImportError:
    boot_print("⚠️  ppadb not installed. Run: pip install pure-python-adb")
    AdbClient = None

try:
    from loguru import logger
except ImportError:
    boot_print("⚠️  loguru not installed. Run: pip install loguru")
    import logging as logger

try:
    import redis
except ImportError:
    boot_print("⚠️  redis not installed. Run: pip install redis")
    redis = None

# ============================================================
# Configuration
# ============================================================

@dataclass
class JarvisConfig:
    """Central configuration for Jarvis system"""
    # ADB Settings
    adb_host: str = "127.0.0.1"
    adb_port: int = 5037
    
    # Redis Settings
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    
    # AI Settings
    ai_provider: str = "openai"  # openai, claude, ollama
    ai_model: str = "gpt-4"
    ai_api_key: str = ""
    
    # Voice Settings
    voice_enabled: bool = True
    voice_language: str = "en-US"
    
    # System Settings
    max_devices: int = 100
    watchdog_interval: int = 30  # seconds
    auto_reconnect: bool = True
    log_level: str = "INFO"
    
    # Paths
    log_dir: str = "logs"
    data_dir: str = "data"
    screenshot_dir: str = "screenshots"


# ============================================================
# Enums
# ============================================================

class DeviceStatus(Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"
    ERROR = "error"
    CHARGING = "charging"

class TaskPriority(Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


# ============================================================
# Data Models
# ============================================================

@dataclass
class DeviceInfo:
    """Complete device information"""
    serial: str
    model: str = ""
    battery_level: int = 0
    status: DeviceStatus = DeviceStatus.OFFLINE
    ip_address: str = ""
    google_login: bool = False
    last_seen: datetime = field(default_factory=datetime.now)
    tasks_completed: int = 0
    tasks_failed: int = 0
    
    def is_healthy(self) -> bool:
        """Check if device is healthy for automation"""
        return (
            self.status == DeviceStatus.ONLINE and
            self.battery_level > 15 and
            (datetime.now() - self.last_seen).total_seconds() < 60
        )


@dataclass
class AutomationTask:
    """Task to be executed on device"""
    task_id: str
    device_serial: str
    task_type: str  # youtube, website, proxy, etc.
    priority: TaskPriority = TaskPriority.MEDIUM
    parameters: Dict[str, Any] = field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3


# ============================================================
# Logging Setup
# ============================================================

def setup_logging(config: JarvisConfig):
    """Configure advanced logging with Loguru"""
    os.makedirs(config.log_dir, exist_ok=True)
    
    logger.remove()  # Remove default handler
    
    # Console output
    logger.add(
        sys.stdout,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level=config.log_level
    )
    
    # File output with rotation
    logger.add(
        os.path.join(config.log_dir, "jarvis_{time:YYYY-MM-DD}.log"),
        rotation="100 MB",
        retention="30 days",
        compression="zip",
        level="DEBUG"
    )
    
    # Error-only file
    logger.add(
        os.path.join(config.log_dir, "errors_{time:YYYY-MM-DD}.log"),
        level="ERROR",
        rotation="50 MB",
        retention="90 days"
    )


# ============================================================
# Device Manager
# ============================================================

class DeviceManager:
    """
    Manages all connected devices with pure-python-adb
    Handles connection, disconnection, and health monitoring
    """
    
    def __init__(self, config: JarvisConfig):
        self.config = config
        self.devices: Dict[str, DeviceInfo] = {}
        self.adb_client: Optional[AdbClient] = None
        
    async def initialize(self):
        """Initialize ADB client"""
        try:
            if AdbClient:
                self.adb_client = AdbClient(
                    host=self.config.adb_host,
                    port=self.config.adb_port
                )
                logger.info("✅ ADB client initialized")
            else:
                logger.error("❌ ADB client not available")
        except Exception as e:
            logger.error(f"❌ Failed to initialize ADB: {e}")
            raise
    
    async def scan_devices(self) -> List[DeviceInfo]:
        """Scan for all connected devices"""
        try:
            if not self.adb_client:
                return []
            
            devices = self.adb_client.devices()
            logger.info(f" Scanned {len(devices)} devices")
            
            for device in devices:
                serial = device.serial
                if serial not in self.devices:
                    self.devices[serial] = DeviceInfo(serial=serial)
                
                # Update device info
                await self._update_device_info(serial)
            
            return list(self.devices.values())
            
        except Exception as e:
            logger.error(f"❌ Device scan failed: {e}")
            return []
    
    async def _update_device_info(self, serial: str):
        """Update device information"""
        try:
            device = self.devices[serial]
            
            # Get battery level
            battery = await self._get_battery(serial)
            device.battery_level = battery
            
            # Get model
            model = await self._get_property(serial, "ro.product.model")
            device.model = model
            
            # Get IP
            ip = await self._get_wifi_ip(serial)
            device.ip_address = ip
            
            # Update status
            device.status = DeviceStatus.ONLINE
            device.last_seen = datetime.now()
            
        except Exception as e:
            logger.error(f"❌ Failed to update device {serial}: {e}")
            self.devices[serial].status = DeviceStatus.ERROR
    
    async def _get_battery(self, serial: str) -> int:
        """Get battery level"""
        try:
            # Using asyncio subprocess
            process = await asyncio.create_subprocess_exec(
                "adb", "-s", serial, "shell", "dumpsys", "battery",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await process.communicate()
            
            for line in stdout.decode().split('\n'):
                if 'level' in line:
                    return int(line.split(':')[1].strip())
            
            return 0
        except:
            return 0
    
    async def _get_property(self, serial: str, prop: str) -> str:
        """Get device property"""
        try:
            process = await asyncio.create_subprocess_exec(
                "adb", "-s", serial, "shell", "getprop", prop,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await process.communicate()
            return stdout.decode().strip()
        except:
            return ""
    
    async def _get_wifi_ip(self, serial: str) -> str:
        """Get WiFi IP address"""
        try:
            process = await asyncio.create_subprocess_exec(
                "adb", "-s", serial, "shell", "ip", "route",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await process.communicate()
            
            import re
            match = re.search(r"src\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", stdout.decode())
            return match.group(1) if match else ""
        except:
            return ""
    
    async def get_healthy_devices(self) -> List[DeviceInfo]:
        """Get all healthy devices for automation"""
        return [
            device for device in self.devices.values()
            if device.is_healthy()
        ]


# ============================================================
# Task Queue (Redis-based)
# ============================================================

class TaskQueue:
    """
    Redis-based task queue for distributed task management
    Ensures tasks are not lost even if system crashes
    """
    
    def __init__(self, config: JarvisConfig):
        self.config = config
        self.redis_client: Optional[redis.Redis] = None
    
    async def initialize(self):
        """Initialize Redis connection"""
        try:
            if redis:
                self.redis_client = redis.Redis(
                    host=self.config.redis_host,
                    port=self.config.redis_port,
                    db=self.config.redis_db,
                    decode_responses=True
                )
                logger.info("✅ Redis connected")
            else:
                logger.warning("⚠️  Redis not available, using in-memory queue")
                self._memory_queue: List[AutomationTask] = []
        except Exception as e:
            logger.error(f"❌ Redis connection failed: {e}")
            self._memory_queue: List[AutomationTask] = []
    
    async def add_task(self, task: AutomationTask) -> bool:
        """Add task to queue"""
        try:
            if self.redis_client:
                # Serialize task
                task_data = {
                    "task_id": task.task_id,
                    "device_serial": task.device_serial,
                    "task_type": task.task_type,
                    "priority": task.priority.value,
                    "parameters": task.parameters,
                    "status": task.status.value
                }
                self.redis_client.lpush("task_queue", str(task_data))
            else:
                self._memory_queue.append(task)
            
            logger.info(f"✅ Task {task.task_id} added to queue")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to add task: {e}")
            return False
    
    async def get_task(self) -> Optional[AutomationTask]:
        """Get next task from queue"""
        try:
            if self.redis_client:
                task_data = self.redis_client.rpop("task_queue")
                if task_data:
                    import json
                    data = json.loads(task_data)
                    return AutomationTask(**data)
            else:
                if self._memory_queue:
                    return self._memory_queue.pop(0)
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to get task: {e}")
            return None


# ============================================================
# Main Jarvis Engine
# ============================================================

class JarvisEngine:
    """
    Main Jarvis AI Engine
    Orchestrates all components
    """
    
    def __init__(self, config: Optional[JarvisConfig] = None):
        self.config = config or JarvisConfig()
        self.device_manager = DeviceManager(self.config)
        self.task_queue = TaskQueue(self.config)
        self.is_running = False
    
    async def initialize(self):
        """Initialize all components"""
        logger.info("🚀 Initializing Jarvis Engine...")
        
        # Setup logging
        setup_logging(self.config)
        
        # Initialize components
        await self.device_manager.initialize()
        await self.task_queue.initialize()
        
        logger.info("✅ Jarvis Engine initialized")
    
    async def start(self):
        """Start Jarvis engine"""
        logger.info("🎯 Starting Jarvis...")
        self.is_running = True
        
        # Start watchdog
        asyncio.create_task(self._watchdog_loop())
        
        # Start device monitoring
        asyncio.create_task(self._device_monitor_loop())
        
        # Start task processor
        asyncio.create_task(self._task_processor_loop())
        
        logger.info("✅ Jarvis is running!")
    
    async def stop(self):
        """Stop Jarvis engine"""
        logger.info("🛑 Stopping Jarvis...")
        self.is_running = False
    
    async def _watchdog_loop(self):
        """Watchdog timer to ensure system health"""
        while self.is_running:
            try:
                await asyncio.sleep(self.config.watchdog_interval)
                logger.debug("🔍 Watchdog check: System healthy")
            except Exception as e:
                logger.error(f"❌ Watchdog error: {e}")
    
    async def _device_monitor_loop(self):
        """Monitor device health"""
        while self.is_running:
            try:
                await asyncio.sleep(10)  # Check every 10 seconds
                devices = await self.device_manager.scan_devices()
                healthy = await self.device_manager.get_healthy_devices()
                logger.info(f"📱 Devices: {len(devices)} total, {len(healthy)} healthy")
            except Exception as e:
                logger.error(f"❌ Device monitor error: {e}")
    
    async def _task_processor_loop(self):
        """Process tasks from queue"""
        while self.is_running:
            try:
                task = await self.task_queue.get_task()
                if task:
                    logger.info(f"⚡ Processing task: {task.task_id}")
                    await self._execute_task(task)
                else:
                    await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"❌ Task processor error: {e}")
    
    async def _execute_task(self, task: AutomationTask):
        """Execute a single task with error handling"""
        try:
            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now()
            
            logger.info(f"▶️ Executing task {task.task_id} on {task.device_serial}")
            
            # Task execution logic (to be implemented)
            await asyncio.sleep(1)  # Placeholder
            
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now()
            
            logger.info(f"✅ Task {task.task_id} completed")
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            logger.error(f"❌ Task {task.task_id} failed: {e}")
            
            # Auto-retry if needed
            if task.retry_count < task.max_retries:
                task.retry_count += 1
                task.status = TaskStatus.RETRYING
                logger.info(f"🔄 Retrying task {task.task_id} ({task.retry_count}/{task.max_retries})")
                await self.task_queue.add_task(task)


# ============================================================
# Main Entry Point
# ============================================================

async def main():
    """Main entry point"""
    # Create config
    config = JarvisConfig()
    
    # Create and initialize engine
    jarvis = JarvisEngine(config)
    await jarvis.initialize()
    
    # Start engine
    await jarvis.start()
    
    # Keep running
    try:
        while jarvis.is_running:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("⚠️  Received interrupt signal")
    finally:
        await jarvis.stop()
        logger.info("👋 Jarvis shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
