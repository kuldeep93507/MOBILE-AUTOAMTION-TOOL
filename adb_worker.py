"""
Background Worker for ADB Commands
Uses QThread to prevent UI blocking
"""
from PyQt5.QtCore import QThread, pyqtSignal
import queue
import time


class ADBCommand:
    """Represents a single ADB command"""
    def __init__(self, serial: str, command: str, callback=None):
        self.serial = serial
        self.command = command
        self.callback = callback
        self.timestamp = time.time()


class ADBWorker(QThread):
    """
    Background worker thread for executing ADB commands
    Prevents UI blocking by running all ADB operations in separate thread
    """
    
    # Signals
    command_started = pyqtSignal(str, str)  # serial, command
    command_completed = pyqtSignal(str, str, bool, str)  # serial, command, success, output
    queue_status = pyqtSignal(int, int)  # pending, completed
    
    def __init__(self):
        super().__init__()
        self.command_queue = queue.Queue()
        self.running = True
        self.processed_count = 0
        self._poll_timeout_s = 0.25
        
    def run(self):
        """Main worker loop"""
        import adb_controller_fast as adb_fast
        
        while self.running:
            try:
                # Get next command from queue (short timeout helps graceful stop)
                cmd = self.command_queue.get(timeout=self._poll_timeout_s)
                
                # Emit started signal
                self.command_started.emit(cmd.serial, cmd.command)
                
                # Execute command using fast ADB
                success = False
                output = ""
                
                try:
                    if cmd.command == "wake_and_unlock":
                        success = adb_fast.wake_and_unlock(cmd.serial)
                        output = "Wake & unlock complete"
                    
                    elif cmd.command == "home":
                        success = adb_fast.press_home(cmd.serial)
                        output = "Home pressed"
                    
                    elif cmd.command == "back":
                        success = adb_fast.press_back(cmd.serial)
                        output = "Back pressed"
                    
                    elif cmd.command == "swipe_up":
                        success = adb_fast.swipe_up(cmd.serial)
                        output = "Swipe up done"
                    
                    elif cmd.command == "swipe_down":
                        success = adb_fast.swipe_down(cmd.serial)
                        output = "Swipe down done"
                    
                    elif cmd.command == "swipe_left":
                        success = adb_fast.swipe_left(cmd.serial)
                        output = "Swipe left done"
                    
                    elif cmd.command == "swipe_right":
                        success = adb_fast.swipe_right(cmd.serial)
                        output = "Swipe right done"
                    
                    elif cmd.command.startswith("tap "):
                        parts = cmd.command.split()
                        if len(parts) == 3:
                            x, y = int(parts[1]), int(parts[2])
                            success = adb_fast.tap_screen(cmd.serial, x, y)
                            output = f"Tap ({x},{y}) done"
                    
                    elif cmd.command.startswith("text "):
                        text = cmd.command[5:]
                        success = adb_fast.input_text(cmd.serial, text)
                        output = f"Text input done"
                    
                    elif cmd.command.startswith("url "):
                        url = cmd.command[4:]
                        success = adb_fast.open_url(cmd.serial, url)
                        output = f"URL opened"
                    
                    elif cmd.command == "youtube":
                        success = adb_fast.open_youtube(cmd.serial)
                        output = "YouTube opened"
                    
                    elif cmd.command == "volume_up":
                        success = adb_fast.volume_up(cmd.serial)
                        output = "Volume up"
                    
                    elif cmd.command == "volume_down":
                        success = adb_fast.volume_down(cmd.serial)
                        output = "Volume down"
                    
                    elif cmd.command == "mute":
                        success = adb_fast.mute_toggle(cmd.serial)
                        output = "Mute toggled"
                    
                    elif cmd.command == "notifications":
                        success = adb_fast.open_notifications(cmd.serial)
                        output = "Notifications opened"
                    
                    elif cmd.command == "clear_recents":
                        success = adb_fast.clear_recents(cmd.serial)
                        output = "Recents cleared"
                    
                    elif cmd.command == "wifi_enable":
                        success = adb_fast.enable_wifi(cmd.serial)
                        output = "WiFi enabled"
                    
                    elif cmd.command == "wifi_disable":
                        success = adb_fast.disable_wifi(cmd.serial)
                        output = "WiFi disabled"
                    
                    elif cmd.command == "airplane_on":
                        success = adb_fast.enable_airplane_mode(cmd.serial)
                        output = "Airplane mode ON"
                    
                    elif cmd.command == "airplane_off":
                        success = adb_fast.disable_airplane_mode(cmd.serial)
                        output = "Airplane mode OFF"
                    
                    else:
                        # Generic shell command
                        from adb_controller_fast import get_adb_client
                        client = get_adb_client()
                        device = client.device(cmd.serial)
                        if device:
                            output = device.shell(cmd.command)
                            success = True
                    
                    self.processed_count += 1
                    
                    # Emit completed signal
                    self.command_completed.emit(cmd.serial, cmd.command, success, output)
                    
                    # Execute callback if provided (never let callback crash worker)
                    if cmd.callback:
                        try:
                            cmd.callback(success, output)
                        except Exception:
                            pass
                    
                except Exception as e:
                    self.command_completed.emit(cmd.serial, cmd.command, False, str(e))
                    # Keep callback behavior consistent for caller logic.
                    if cmd.callback:
                        try:
                            cmd.callback(False, str(e))
                        except Exception:
                            pass
                
                # Mark task as done
                self.command_queue.task_done()
                
                # Emit queue status
                self.queue_status.emit(self.command_queue.qsize(), self.processed_count)
                
            except queue.Empty:
                # No commands in queue, continue waiting
                continue
            except Exception as e:
                print(f"Worker error: {e}")
    
    def add_command(self, serial: str, command: str, callback=None):
        """Add command to queue"""
        cmd = ADBCommand(serial, command, callback)
        self.command_queue.put(cmd)
    
    def add_commands_batch(self, commands: list):
        """Add multiple commands at once"""
        for cmd in commands:
            self.command_queue.put(cmd)
    
    def stop(self):
        """Stop worker thread"""
        self.running = False
        self.wait(3000)
    
    def queue_size(self) -> int:
        """Get pending command count"""
        return self.command_queue.qsize()
    
    def is_idle(self) -> bool:
        """Check if worker is idle"""
        return self.command_queue.empty()


# Global worker instance
_global_worker = None

def get_worker() -> ADBWorker:
    """Get or create global worker"""
    global _global_worker
    if _global_worker is None:
        _global_worker = ADBWorker()
        _global_worker.start()
    return _global_worker

def stop_worker():
    """Stop global worker"""
    global _global_worker
    if _global_worker:
        _global_worker.stop()
        _global_worker = None
