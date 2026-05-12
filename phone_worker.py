"""
Dedicated Worker for Each Phone
Each phone gets its own command queue and worker thread
"""
from PyQt5.QtCore import QThread, pyqtSignal
import queue
import time
from u2_controller import get_device as get_u2_device


class PhoneWorker(QThread):
    """
    Dedicated worker thread for a single phone
    Processes commands sequentially for that specific device
    """
    
    # Signals
    command_started = pyqtSignal(str, str)  # serial, command
    command_completed = pyqtSignal(str, str, bool, str)  # serial, command, success, output
    worker_status = pyqtSignal(str, str)  # serial, status message
    
    def __init__(self, serial: str):
        super().__init__()
        self.serial = serial
        self.command_queue = queue.Queue()
        self.running = True
        self.processed_count = 0
        self.is_processing = False
        
    def run(self):
        """Main worker loop - process commands for this phone"""
        self.worker_status.emit(self.serial, "Worker started")
        
        while self.running:
            try:
                # Get next command from queue (blocks until available)
                cmd = self.command_queue.get(timeout=1)
                self.is_processing = True
                
                # Emit started signal
                self.command_started.emit(self.serial, cmd.action_name)
                
                # Execute command using UIAutomator2
                success = False
                output = ""
                
                try:
                    u2_dev = get_u2_device(self.serial)
                    
                    if cmd.action_name == "Wake Screen":
                        success = u2_dev.wake_and_unlock()
                        output = "Wake & unlock done"
                    
                    elif cmd.action_name == "Lock Screen":
                        if u2_dev.ensure_connected():
                            u2_dev.device.press("power")
                            success = True
                            output = "Screen locked"
                        else:
                            success = False
                            output = "Connection failed"
                    
                    elif cmd.action_name == "Home":
                        success = u2_dev.press_home()
                        output = "Home pressed"
                    
                    elif cmd.action_name == "Back":
                        success = u2_dev.press_back()
                        output = "Back pressed"
                    
                    elif cmd.action_name == "Scroll Up":
                        success = u2_dev.swipe_up()
                        output = "Swipe up done"
                    
                    elif cmd.action_name == "Scroll Down":
                        success = u2_dev.swipe_down()
                        output = "Swipe down done"
                    
                    elif cmd.action_name == "Left":
                        success = u2_dev.swipe_left()
                        output = "Swipe left done"
                    
                    elif cmd.action_name == "Right":
                        success = u2_dev.swipe_right()
                        output = "Swipe right done"
                    
                    elif cmd.action_name == "Volume Up":
                        success = u2_dev.volume_up()
                        output = "Volume up"
                    
                    elif cmd.action_name == "Volume Down":
                        success = u2_dev.volume_down()
                        output = "Volume down"
                    
                    elif cmd.action_name == "Mute Toggle":
                        success = u2_dev.mute()
                        output = "Mute toggled"
                    
                    elif cmd.action_name == "Open Notification":
                        success = u2_dev.open_notifications()
                        output = "Notifications opened (u2)"
                        if not success and u2_dev.ensure_connected():
                            try:
                                u2_dev.device.shell("cmd statusbar expand-notifications")
                                success = True
                                output = "Notifications opened (cmd statusbar)"
                            except Exception as e2:
                                output = str(e2)
                    
                    elif cmd.action_name == "Clear Recents":
                        success = u2_dev.clear_recents()
                        output = "Recents cleared"
                    
                    elif cmd.action_name == "YouTube Open":
                        success = u2_dev.open_youtube()
                        output = "YouTube opened"
                    
                    elif cmd.action_name == "Recent Apps":
                        if u2_dev.ensure_connected():
                            u2_dev.device.shell("input keyevent KEYCODE_APP_SWITCH")
                            success = True
                            output = "Recent apps"
                        else:
                            success = False
                            output = "Connection failed"
                    
                    elif cmd.action_name.startswith("shell:"):
                        # Generic shell command
                        shell_cmd = cmd.action_name[6:]  # Remove "shell:" prefix
                        if u2_dev.ensure_connected():
                            result = u2_dev.device.shell(shell_cmd)
                            success = True
                            # uiautomator2 may return str OR tuple(stdout, exit_code)
                            if isinstance(result, tuple):
                                out0 = result[0] if len(result) > 0 else ""
                                out1 = result[1] if len(result) > 1 else ""
                                output = f"{out0} {out1}".strip() or "Command executed"
                            else:
                                output = str(result).strip() if result else "Command executed"
                            output = output[:200]
                        else:
                            success = False
                            output = "Connection failed"
                    
                    else:
                        # Try as shell command
                        if u2_dev.ensure_connected():
                            result = u2_dev.device.shell(cmd.action_name)
                            success = True
                            if isinstance(result, tuple):
                                out0 = result[0] if len(result) > 0 else ""
                                out1 = result[1] if len(result) > 1 else ""
                                result_text = f"{out0} {out1}".strip()
                            else:
                                result_text = str(result).strip() if result else ""
                            output = f"Command executed: {cmd.action_name}"
                            if result_text:
                                output = f"{output} | {result_text[:140]}"
                        else:
                            success = False
                            output = "Connection failed"
                    
                    self.processed_count += 1
                    
                    # Emit completed signal
                    self.command_completed.emit(self.serial, cmd.action_name, success, output)
                    
                    # Execute callback if provided
                    if cmd.callback:
                        cmd.callback(success, output)
                    
                except Exception as e:
                    self.command_completed.emit(self.serial, cmd.action_name, False, str(e))
                
                self.is_processing = False
                # Mark task as done
                self.command_queue.task_done()
                
            except queue.Empty:
                # No commands in queue, continue waiting
                continue
            except Exception as e:
                self.worker_status.emit(self.serial, f"Error: {str(e)}")
                self.is_processing = False
    
    def add_command(self, action_name: str, callback=None):
        """Add command to this phone's queue"""
        cmd = PhoneCommand(action_name, callback)
        self.command_queue.put(cmd)
    
    def stop(self):
        """Stop worker thread"""
        self.running = False
        self.wait()
    
    def queue_size(self) -> int:
        """Get pending command count"""
        return self.command_queue.qsize()
    
    def is_idle(self) -> bool:
        """Check if worker is idle"""
        return self.command_queue.empty() and not self.is_processing


class PhoneCommand:
    """Represents a single command for a phone"""
    def __init__(self, action_name: str, callback=None):
        self.action_name = action_name
        self.callback = callback
        self.timestamp = time.time()


class PhoneWorkerManager:
    """
    Manages dedicated workers for all phones
    Creates one worker per phone
    """
    
    def __init__(self):
        self.workers = {}  # serial -> PhoneWorker
    
    def get_worker(self, serial: str) -> PhoneWorker:
        """Get or create worker for a specific phone"""
        if serial not in self.workers:
            worker = PhoneWorker(serial)
            worker.start()
            self.workers[serial] = worker
        
        return self.workers[serial]
    
    def add_command(self, serial: str, action_name: str, callback=None):
        """Add command to specific phone's worker"""
        worker = self.get_worker(serial)
        worker.add_command(action_name, callback)
    
    def stop_all(self):
        """Stop all workers"""
        for serial, worker in self.workers.items():
            worker.stop()
        self.workers.clear()
    
    def get_worker_status(self) -> dict:
        """Get status of all workers"""
        status = {}
        for serial, worker in self.workers.items():
            status[serial] = {
                "running": worker.isRunning(),
                "processing": worker.is_processing,
                "queue_size": worker.queue_size(),
                "processed": worker.processed_count
            }
        return status
    
    def remove_worker(self, serial: str):
        """Remove worker for disconnected phone"""
        if serial in self.workers:
            self.workers[serial].stop()
            del self.workers[serial]


# Global manager instance
_phone_worker_manager = None

def get_phone_manager() -> PhoneWorkerManager:
    """Get or create global phone worker manager"""
    global _phone_worker_manager
    if _phone_worker_manager is None:
        _phone_worker_manager = PhoneWorkerManager()
    return _phone_worker_manager

def stop_all_phone_workers():
    """Stop all phone workers"""
    global _phone_worker_manager
    if _phone_worker_manager:
        _phone_worker_manager.stop_all()
        _phone_worker_manager = None
