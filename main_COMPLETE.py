"""
MMB Mobile Bot - Complete Rebuild
Based on cursor folder structure analysis
"""

import sys
import os
import time
import json
import threading
import re
import subprocess
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional
from pathlib import Path

# Suppress Qt warnings
os.environ["QT_LOGGING_RULES"] = "*.warning=false;*.debug=false"
# Qt native crash mitigation on some Windows GPU/driver stacks
os.environ.setdefault("QT_OPENGL", "software")

from PyQt5.QtCore import (
    Qt, QThread, pyqtSignal, QTimer, QObject
)
from PyQt5.QtGui import (
    QFont, QColor, QIcon, QPixmap
)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QLineEdit, QTextEdit,
    QPlainTextEdit, QListWidget, QListWidgetItem, QStackedWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox,
    QSpinBox, QComboBox, QGroupBox, QMessageBox, QProgressBar,
    QSplitter, QTabWidget, QFileDialog, QInputDialog, QSlider,
    QScrollArea
)

# Import backend modules
import adb_controller as adb
import adb_controller_fast as adb_fast
from adb_worker import get_worker, ADBCommand
from u2_controller import get_device as get_u2_device
from phone_worker import get_phone_manager
from youtube_mobile_bot import YouTubeMobileBot
from human_scroller import HumanScroller
from ad_safety import AdSafetyController
from adsense_controller import AdSenseController
from app_manager import AppManager
from superproxy_controller import ProxyController
import nekobox_qr_from_proxy as nekobox_qr
from scheduler import TaskScheduler
from screen_viewer import ScreenViewer
from device_settings import DeviceSettings
from mobile_dialogs import MobileDialogs
import android_keyevents as ak
import proxy_checker_cleaner as proxy_checker

try:
    import speech_recognition as sr
except Exception:
    sr = None


class UIParallelDeviceWorker(QObject):
    """In-process worker: scan devices + parallel actions (not adb_worker.QThread queue)."""
    devices_found = pyqtSignal(list)
    log_message = pyqtSignal(str, str)  # message, type (info/error/success)
    progress_update = pyqtSignal(str, int)  # serial, progress%
    action_complete = pyqtSignal(str, str)  # serial, action result
    
    def __init__(self):
        super().__init__()
        self.running = False
        self.executor = ThreadPoolExecutor(max_workers=20)
    
    def scan_devices(self):
        """Scan for connected devices"""
        try:
            devices = adb.list_devices()
            self.devices_found.emit(devices)
            self.log_message.emit(f"Found {len(devices)} devices", "success")
        except Exception as e:
            self.log_message.emit(f"Scan error: {str(e)}", "error")
    
    def execute_on_devices(self, action_func, serials: List[str], **kwargs):
        """Execute action on multiple devices in parallel"""
        self.running = True
        
        def run_action(serial):
            if not self.running:
                return
            try:
                result = action_func(serial, **kwargs)
                self.action_complete.emit(serial, result)
                self.progress_update.emit(serial, 100)
            except Exception as e:
                self.log_message.emit(f"{serial}: {str(e)}", "error")
                self.progress_update.emit(serial, -1)
        
        futures = {self.executor.submit(run_action, s): s for s in serials}
        for future in as_completed(futures):
            serial = futures[future]
            try:
                future.result()
            except Exception as e:
                self.log_message.emit(f"{serial} failed: {str(e)}", "error")
        
        self.running = False


class VoiceCommandWorker(QThread):
    """Background mic listener for Jarvis voice commands."""
    command_detected = pyqtSignal(str)
    status_update = pyqtSignal(str, str)  # message, type

    def __init__(self, wake_word: str = "jarvis"):
        super().__init__()
        self.wake_word = wake_word.lower()
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        if sr is None:
            self.status_update.emit(
                "❌ Voice control unavailable: install SpeechRecognition + PyAudio",
                "error",
            )
            return

        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 220
        recognizer.dynamic_energy_threshold = True
        recognizer.pause_threshold = 0.6
        recognizer.non_speaking_duration = 0.2

        try:
            with sr.Microphone() as source:
                self.status_update.emit("🎤 Jarvis listening started", "success")
                try:
                    recognizer.adjust_for_ambient_noise(source, duration=0.5)
                except Exception:
                    pass

                while self._running:
                    try:
                        audio = recognizer.listen(source, timeout=1, phrase_time_limit=5)
                    except sr.WaitTimeoutError:
                        continue
                    except Exception as e:
                        self.status_update.emit(f"Voice listen error: {e}", "error")
                        continue

                    try:
                        text = recognizer.recognize_google(audio).strip().lower()
                    except sr.UnknownValueError:
                        continue
                    except sr.RequestError:
                        self.status_update.emit("Voice API unavailable (check internet)", "error")
                        time.sleep(0.8)
                        continue
                    except Exception as e:
                        self.status_update.emit(f"Voice recognition failed: {e}", "error")
                        continue

                    if not text:
                        continue

                    self.status_update.emit(f"🎧 Heard raw: {text}", "info")
                    normalized = text.replace("-", " ")
                    wake_variants = (
                        self.wake_word,
                        "jarvis",
                        "jar viz",
                        "jarviss",
                        "service",
                        "jervis",
                    )
                    wake_used = None
                    for variant in wake_variants:
                        if variant in normalized:
                            wake_used = variant
                            break
                    if wake_used:
                        command = normalized.split(wake_used, 1)[1].strip(" ,.:;-")
                        if command:
                            self.command_detected.emit(command)
                            self.status_update.emit(f"🎙 Heard: {command}", "info")
                        else:
                            self.status_update.emit("🎙 Wake word heard, command missing", "info")
                    else:
                        # Always-listen mode: try to execute spoken command directly.
                        self.command_detected.emit(normalized)
                        self.status_update.emit(f"🎙 Direct command: {normalized}", "info")
        except Exception as e:
            self.status_update.emit(f"Mic init failed: {e}", "error")
            return
        finally:
            self.status_update.emit("🎤 Jarvis listening stopped", "info")


class MMBMobileBotWindow(QMainWindow):
    """Main application window"""
    ui_log_signal = pyqtSignal(str, str)  # message, type
    battery_ui_signal = pyqtSignal(int, int, bool)  # row, level, is_charging
    
    def __init__(self):
        super().__init__()
        
        # Window settings
        self.setWindowTitle("MMB — Mobile Management Bot | Complete Android Control + YouTube Automation")
        self.setGeometry(50, 30, 1600, 1000)
        
        # State
        self.selected_device_serial = None
        self.broadcast_mode = True
        self.connected_devices = []
        self.device_progress = {}  # serial -> progress%
        self.device_status = {}    # serial -> status text
        self.adsense_websites = []  # Store AdSense websites
        self.dark_mode = False  # Dark mode state
        self.wifi_mode = False  # WiFi mode state
        self.device_checkboxes = {}  # serial -> checkbox state
        self.warmup_stop_event = threading.Event()
        self.voice_worker = None
        
        # Global QThread worker from adb_worker.py (command queue — do not overwrite)
        self.adb_queue_worker = get_worker()
        self.adb_queue_worker.command_completed.connect(self.on_adb_command_completed)
        
        # Fast mode flag (use pure-python-adb)
        self.use_fast_adb = True
        
        # UIAutomator2 mode (FASTEST)
        self.use_uiautomator2 = True
        self.ui_log_signal.connect(self.add_log)
        self.battery_ui_signal.connect(self._apply_battery_ui_update)
        
        # Phone Worker Manager (dedicated worker per phone)
        self.phone_manager = get_phone_manager()
        
        # Connect phone worker signals
        # Note: Signals will be connected when workers are created
        
        # YT Scheduler state
        self.yt_scheduler_timer = None
        self.yt_scheduler_running = False
        self.yt_scheduler_paused = False
        self.yt_scheduler_runs_today = 0
        self.yt_scheduler_last_run = None
        
        # AdSense Scheduler state
        self.adsense_scheduler_timer = None
        self.adsense_scheduler_running = False
        self.adsense_scheduler_paused = False
        self.adsense_scheduler_runs_today = 0
        self.adsense_scheduler_last_run = None
        
        # Backend controllers
        self.youtube_bot = YouTubeMobileBot()
        self.ad_safety = AdSafetyController()
        self.adsense_bot = AdSenseController()
        self.app_manager = AppManager()
        self.proxy_controller = ProxyController()
        self.scheduler = TaskScheduler()
        self.screen_viewer = ScreenViewer()
        self.device_settings = DeviceSettings()
        self.dialogs = MobileDialogs()
        self.scroller = HumanScroller()
        self._empty_scan_streak = 0
        self._adb_recover_busy = False
        self._adb_recover_last_ts = 0.0
        self._usb_stabilized_serials = set()
        self._wifi_known_endpoints = set()
        self._wifi_usb_serial_to_endpoint: dict[str, str] = {}
        self._wifi_reconnect_pause_until = 0.0
        self._wifi_reconnect_busy = False
        self._safe_stability_mode = True
        self._wifi_store_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi_endpoints.json")
        self._load_wifi_known_endpoints()
        self._worker_signals_bound = set()
        self._wifi_keepalive_tick_n = 0
        
        # Setup UI (this creates stacked_widget)
        self.setup_ui()
        
        # UI-side parallel scan/actions worker (separate from adb_queue_worker)
        self.ui_device_worker = UIParallelDeviceWorker()
        self.ui_device_worker.devices_found.connect(self.on_devices_found)
        self.ui_device_worker.log_message.connect(self.add_log)
        self.ui_device_worker.progress_update.connect(self.on_progress_update)
        self.ui_device_worker.action_complete.connect(self.on_action_complete)
        
        # Auto-scan timer (after UI setup)
        self.scan_timer = QTimer()
        self.scan_timer.timeout.connect(self.scan_devices)
        # Auto periodic scan disabled for stability; use manual scan button.
        # self.scan_timer.start(10000)  # Scan every 10 seconds

        # WiFi keepalive timer: sends lightweight heartbeat + reconnects missing endpoints.
        self.wifi_keepalive_timer = QTimer()
        self.wifi_keepalive_timer.timeout.connect(self._wifi_keepalive_tick)
        self.wifi_keepalive_timer.start(30000)  # every 30s (lighter for many devices)
        
        # Initial auto-scan disabled for stability; use "Scan Devices" button manually.
        # QTimer.singleShot(1000, self.scan_devices)
    
    def setup_ui(self):
        """Setup complete UI"""
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Initialize stacked_widget FIRST (before any UI that might trigger signals)
        self.stacked_widget = QStackedWidget()
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(5)
        main_layout.setContentsMargins(5, 5, 5, 5)
        
        # 1. Red header
        main_layout.addWidget(self.create_header())
        
        # 2. ADB status bar
        main_layout.addWidget(self.create_adb_status())
        
        # 3. Connection panel
        main_layout.addWidget(self.create_connection_panel())
        
        # 4. Control bar (Keyword + URL)
        main_layout.addWidget(self.create_control_bar())
        
        # 5. Main content (Device table + Right panel with sidebar)
        main_layout.addWidget(self.create_main_content(), 1)
        
        # 6. Activity log
        main_layout.addWidget(self.create_activity_log())
    
    def create_header(self) -> QWidget:
        """Red header bar with dark mode toggle"""
        header_widget = QWidget()
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(20, 0, 20, 0)
        
        # Title label
        header = QLabel("🤖 MMB — Mobile Management Bot | Complete Control")
        header.setStyleSheet("""
            QLabel {
                background: transparent;
                color: white;
                font-size: 20px;
                font-weight: bold;
                padding: 12px 20px;
            }
        """)
        header.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(header, 1)
        
        # Dark mode toggle button
        self.dark_mode_btn = QPushButton("🌙 Dark Mode")
        self.dark_mode_btn.setFixedHeight(35)
        self.dark_mode_btn.setFixedWidth(120)
        self.dark_mode_btn.setFont(QFont("Arial", 10, QFont.Bold))
        self.dark_mode_btn.setCheckable(True)
        self.dark_mode_btn.clicked.connect(self.toggle_dark_mode)
        self.dark_mode_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.2);
                color: white;
                border: 2px solid rgba(255, 255, 255, 0.5);
                border-radius: 5px;
                padding: 5px 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.3);
            }
            QPushButton:checked {
                background: rgba(255, 255, 255, 0.4);
                border: 2px solid white;
            }
        """)
        header_layout.addWidget(self.dark_mode_btn)
        
        # Set header background
        header_widget.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, 
                    stop:0 #b71c1c, stop:1 #d32f2f);
                border-radius: 5px;
            }
        """)
        header_widget.setFixedHeight(50)
        
        return header_widget
    
    def create_adb_status(self) -> QWidget:
        """ADB status bar"""
        status_widget = QWidget()
        status_layout = QHBoxLayout(status_widget)
        status_layout.setContentsMargins(10, 5, 10, 5)
        
        # ADB status label
        self.adb_status_label = QLabel("🔴 ADB: Checking...")
        self.adb_status_label.setFont(QFont("Arial", 10, QFont.Bold))
        status_layout.addWidget(self.adb_status_label)
        
        # Connected devices count
        self.devices_count_label = QLabel("Devices: 0")
        self.devices_count_label.setFont(QFont("Arial", 10))
        status_layout.addWidget(self.devices_count_label)
        
        # Broadcast mode indicator
        self.broadcast_label = QLabel("📢 Broadcast: ON")
        self.broadcast_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
        status_layout.addWidget(self.broadcast_label)
        
        status_layout.addStretch()
        
        # Check ADB
        if adb.adb_ok():
            self.adb_status_label.setText("🟢 ADB: Connected")
            self.adb_status_label.setStyleSheet("color: #4CAF50;")
        else:
            self.adb_status_label.setText("🔴 ADB: Not Found")
            self.adb_status_label.setStyleSheet("color: #f44336;")
        
        return status_widget
    
    def create_connection_panel(self) -> QWidget:
        """Connection control panel"""
        panel = QGroupBox("🔌 Connection Control")
        panel.setFont(QFont("Arial", 10, QFont.Bold))
        layout = QHBoxLayout(panel)
        
        # Scan button
        scan_btn = QPushButton("🔍 Scan Devices")
        scan_btn.clicked.connect(self.scan_devices)
        scan_btn.setStyleSheet("""
            QPushButton {
                background: #2196F3;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #1976D2;
            }
        """)
        layout.addWidget(scan_btn)
        
        # Connect WiFi button
        wifi_btn = QPushButton("📶 Connect WiFi (5555)")
        wifi_btn.clicked.connect(self.connect_wifi_all)
        wifi_btn.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        layout.addWidget(wifi_btn)
        
        # Disconnect WiFi button
        disconnect_btn = QPushButton("❌ Disconnect WiFi")
        disconnect_btn.clicked.connect(self.disconnect_wifi_all)
        disconnect_btn.setStyleSheet("""
            QPushButton {
                background: #f44336;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        layout.addWidget(disconnect_btn)
        
        # WiFi Mode Toggle (Keep devices wireless)
        self.wifi_mode_btn = QPushButton("📶 WiFi Mode: OFF")
        self.wifi_mode_btn.setCheckable(True)
        self.wifi_mode_btn.clicked.connect(self.toggle_wifi_mode)
        self.wifi_mode_btn.setStyleSheet("""
            QPushButton {
                background: #FF9800;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        layout.addWidget(self.wifi_mode_btn)
        
        # Broadcast toggle
        self.broadcast_toggle = QPushButton("📢 Broadcast: ON")
        self.broadcast_toggle.setCheckable(True)
        self.broadcast_toggle.setChecked(True)
        self.broadcast_toggle.clicked.connect(self.toggle_broadcast)
        self.broadcast_toggle.setStyleSheet("""
            QPushButton {
                background: #FF9800;
                color: white;
                padding: 8px 20px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        layout.addWidget(self.broadcast_toggle)

        # Voice control toggle
        self.voice_toggle_btn = QPushButton("🎙 Jarvis: OFF")
        self.voice_toggle_btn.setCheckable(True)
        self.voice_toggle_btn.clicked.connect(self.toggle_voice_control)
        self.voice_toggle_btn.setStyleSheet("""
            QPushButton {
                background: #6A1B9A;
                color: white;
                padding: 8px 18px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:checked {
                background: #8E24AA;
            }
        """)
        layout.addWidget(self.voice_toggle_btn)

        # Quick mic test button
        self.voice_test_btn = QPushButton("🧪 Test Mic")
        self.voice_test_btn.clicked.connect(self.test_mic_once)
        self.voice_test_btn.setStyleSheet("""
            QPushButton {
                background: #455A64;
                color: white;
                padding: 8px 14px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #37474F;
            }
        """)
        layout.addWidget(self.voice_test_btn)

        # Quick lock/unlock controls
        lock_btn = QPushButton("🔒 Lock Device")
        lock_btn.clicked.connect(self.lock_screen)
        lock_btn.setStyleSheet("""
            QPushButton {
                background: #5D4037;
                color: white;
                padding: 8px 18px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #4E342E;
            }
        """)
        layout.addWidget(lock_btn)

        unlock_btn = QPushButton("🔓 Unlock Device")
        unlock_btn.clicked.connect(self.wake_screen)
        unlock_btn.setStyleSheet("""
            QPushButton {
                background: #00897B;
                color: white;
                padding: 8px 18px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #00796B;
            }
        """)
        layout.addWidget(unlock_btn)

        # Live view controls
        live_btn = QPushButton("📺 Live View Start")
        live_btn.clicked.connect(self.start_live_view)
        live_btn.setStyleSheet("""
            QPushButton {
                background: #3949AB;
                color: white;
                padding: 8px 18px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #303F9F;
            }
        """)
        layout.addWidget(live_btn)

        stop_live_btn = QPushButton("🛑 Live View Stop")
        stop_live_btn.clicked.connect(self.stop_live_view)
        stop_live_btn.setStyleSheet("""
            QPushButton {
                background: #6D4C41;
                color: white;
                padding: 8px 18px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #5D4037;
            }
        """)
        layout.addWidget(stop_live_btn)

        # Reload tool
        reload_btn = QPushButton("♻️ Reload Tool")
        reload_btn.clicked.connect(self.reload_tool)
        reload_btn.setStyleSheet("""
            QPushButton {
                background: #455A64;
                color: white;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #37474F;
            }
        """)
        layout.addWidget(reload_btn)
        
        layout.addStretch()
        
        return panel
    
    def create_control_bar(self) -> QWidget:
        """Keyword + URL control bar"""
        bar = QGroupBox("🎮 Quick Controls")
        bar.setFont(QFont("Arial", 10, QFont.Bold))
        layout = QGridLayout(bar)
        
        # Keyword input
        layout.addWidget(QLabel("🔍 Keyword:"), 0, 0)
        self.keyword_input = QLineEdit()
        self.keyword_input.setPlaceholderText("Enter search keyword...")
        self.keyword_input.setStyleSheet("""
            QLineEdit {
                padding: 6px;
                border: 2px solid #2196F3;
                border-radius: 4px;
                font-size: 12px;
            }
        """)
        layout.addWidget(self.keyword_input, 0, 1)
        
        # URL input
        layout.addWidget(QLabel("🔗 URL:"), 0, 2)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Enter website URL...")
        self.url_input.setStyleSheet("""
            QLineEdit {
                padding: 6px;
                border: 2px solid #4CAF50;
                border-radius: 4px;
                font-size: 12px;
            }
        """)
        layout.addWidget(self.url_input, 0, 3)
        
        # Action buttons
        search_btn = QPushButton("🔍 Search Only")
        search_btn.clicked.connect(self.execute_search)
        search_btn.setStyleSheet("QPushButton { background: #2196F3; color: white; padding: 8px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(search_btn, 0, 4)

        home_btn = QPushButton("🏠 Home")
        home_btn.clicked.connect(self.nav_home)
        home_btn.setStyleSheet("QPushButton { background: #673AB7; color: white; padding: 8px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(home_btn, 0, 5)

        back_btn = QPushButton("⬅️ Back")
        back_btn.clicked.connect(self.nav_back)
        back_btn.setStyleSheet("QPushButton { background: #3F51B5; color: white; padding: 8px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(back_btn, 0, 6)

        up_btn = QPushButton("⬆️ Scroll Up")
        up_btn.clicked.connect(self.scroll_up)
        up_btn.setStyleSheet("QPushButton { background: #009688; color: white; padding: 8px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(up_btn, 0, 7)

        down_btn = QPushButton("⬇️ Scroll Down")
        down_btn.clicked.connect(self.scroll_down)
        down_btn.setStyleSheet("QPushButton { background: #FF9800; color: white; padding: 8px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(down_btn, 0, 8)
        
        return bar
    
    def create_main_content(self) -> QWidget:
        """Main content: Device table + Sidebar + Tab content"""
        main_widget = QWidget()
        main_layout = QHBoxLayout(main_widget)
        main_layout.setSpacing(5)

        # Main horizontal splitter: Device table <-> Tabs area (manual resize)
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setChildrenCollapsible(False)
        main_splitter.setHandleWidth(8)

        # Left: Device table
        device_panel = self.create_device_table()
        device_panel.setMinimumWidth(380)
        main_splitter.addWidget(device_panel)

        # Right: Sidebar + tab content (manual resize)
        right_splitter = QSplitter(Qt.Horizontal)
        right_splitter.setChildrenCollapsible(False)
        right_splitter.setHandleWidth(8)

        # Left of right area: Sidebar tabs list
        self.sidebar = self.create_sidebar()
        self.sidebar.setMinimumWidth(140)
        right_splitter.addWidget(self.sidebar)

        # Right of right area: tab content
        self.populate_stacked_widget()
        self.stacked_widget.setMinimumWidth(420)
        right_splitter.addWidget(self.stacked_widget)

        right_splitter.setSizes([200, 920])
        main_splitter.addWidget(right_splitter)
        main_splitter.setSizes([620, 980])

        main_layout.addWidget(main_splitter, 1)
        
        return main_widget
    
    def create_device_table(self) -> QWidget:
        """Device list table with checkboxes (10 columns)"""
        table_widget = QWidget()
        table_layout = QVBoxLayout(table_widget)
        table_layout.setSpacing(5)
        
        # Control buttons for selection
        select_layout = QHBoxLayout()
        
        select_all_btn = QPushButton("✅ Select All")
        select_all_btn.setFixedHeight(30)
        select_all_btn.setFont(QFont("Arial", 9, QFont.Bold))
        select_all_btn.clicked.connect(self.select_all_devices)
        select_all_btn.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                border-radius: 3px;
                padding: 5px 10px;
                font-weight: bold;
            }
        """)
        select_layout.addWidget(select_all_btn)
        
        deselect_all_btn = QPushButton("❌ Deselect All")
        deselect_all_btn.setFixedHeight(30)
        deselect_all_btn.setFont(QFont("Arial", 9, QFont.Bold))
        deselect_all_btn.clicked.connect(self.deselect_all_devices)
        deselect_all_btn.setStyleSheet("""
            QPushButton {
                background: #f44336;
                color: white;
                border-radius: 3px;
                padding: 5px 10px;
                font-weight: bold;
            }
        """)
        select_layout.addWidget(deselect_all_btn)
        
        selected_count_label = QLabel("Selected: 0")
        selected_count_label.setFont(QFont("Arial", 9, QFont.Bold))
        self.selected_count_label = selected_count_label
        select_layout.addWidget(selected_count_label)
        
        select_layout.addStretch()
        table_layout.addLayout(select_layout)
        
        # Device table
        self.device_table = QTableWidget()
        self.device_table.setColumnCount(10)
        self.device_table.setHorizontalHeaderLabels([
            "✓", "Model", "Serial / IP", "Battery", "Like", "Dis", "Sub", "Cmt", "Status", "Prg%"
        ])
        
        # Header styling
        header = self.device_table.horizontalHeader()
        header.setStyleSheet("""
            QHeaderView::section {
                background: #1a237e;
                color: white;
                padding: 8px;
                border: 1px solid #283593;
                font-weight: bold;
                font-size: 12px;
            }
        """)
        header.setSectionResizeMode(QHeaderView.Stretch)
        
        # Table styling
        self.device_table.setStyleSheet("""
            QTableWidget {
                background: white;
                gridline-color: #e0e0e0;
                font-size: 11px;
            }
            QTableWidget::item {
                padding: 6px;
            }
            QTableWidget::item:selected {
                background: #e3f2fd;
                color: black;
            }
        """)
        
        # Selection behavior
        self.device_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.device_table.setAlternatingRowColors(True)
        
        # Click handler for checkbox
        self.device_table.cellClicked.connect(self.on_device_cell_clicked)
        
        table_layout.addWidget(self.device_table)
        
        return table_widget
    
    def create_sidebar(self) -> QListWidget:
        """Left sidebar with tabs (blue background) - Improved alignment"""
        sidebar = QListWidget()
        sidebar.setMinimumWidth(140)
        sidebar.setStyleSheet("""
            QListWidget {
                background: #1a237e;
                border: none;
                font-size: 11px;
                font-weight: bold;
            }
            QListWidget::item {
                color: white;
                padding: 15px 10px;
                border-bottom: 1px solid #283593;
                text-align: center;
            }
            QListWidget::item:selected {
                background: #b71c1c;
                font-weight: bold;
                color: white;
                border-left: 4px solid #ff5722;
            }
            QListWidget::item:hover {
                background: #3949ab;
            }
        """)
        
        # 10 tabs (Wireless removed) - Better names
        tabs = [
            "📱 Navigation",
            "⚙️ System",
            "🎬 YouTube",
            "🔥 Warmup",
            "📱 Apps",
            "🌐 Browser",
            "💰 AdSense",
            "⏰ YT Scheduler",
            "⏰ AdSense Sch",
            "🛡️ SuperProxy",
        ]
        
        for tab_name in tabs:
            item = QListWidgetItem(tab_name)
            item.setTextAlignment(Qt.AlignCenter)
            sidebar.addItem(item)
        
        # Connect signal AFTER adding items
        sidebar.currentRowChanged.connect(self.on_sidebar_changed)
        
        # Set initial row (this will trigger on_sidebar_changed, but stacked_widget exists now)
        sidebar.setCurrentRow(0)
        
        return sidebar
    
    def populate_stacked_widget(self):
        """Add all tab pages to stacked widget (Wireless removed)"""
        self.stacked_widget.addWidget(self.create_navigation_tab())
        self.stacked_widget.addWidget(self.create_system_tab())
        self.stacked_widget.addWidget(self.create_youtube_tab())
        self.stacked_widget.addWidget(self.create_warmup_tab())
        self.stacked_widget.addWidget(self.create_apps_tab())
        self.stacked_widget.addWidget(self.create_browser_tab())
        self.stacked_widget.addWidget(self.create_adsense_tab())
        self.stacked_widget.addWidget(self.create_yt_scheduler_tab())
        self.stacked_widget.addWidget(self.create_adsense_scheduler_tab())
        self.stacked_widget.addWidget(self.create_superproxy_tab())
    
    def create_navigation_tab(self) -> QWidget:
        """Tab 1: Navigation Control - Complete GUI"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("📱 Navigation Control")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === 1. D-PAD + SCROLL (Circular Layout) ===
        dpad_group = QGroupBox("🎮 D-Pad & Scroll Control")
        dpad_group.setFont(QFont("Arial", 11, QFont.Bold))
        dpad_layout = QGridLayout(dpad_group)
        dpad_layout.setSpacing(8)
        
        # Scroll Up
        scroll_up_btn = QPushButton("⬆️ Scroll Up")
        scroll_up_btn.setFixedHeight(45)
        scroll_up_btn.setFont(QFont("Arial", 10, QFont.Bold))
        scroll_up_btn.clicked.connect(self.scroll_up)
        scroll_up_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
            QPushButton:pressed { background: #3d8b40; }
        """)
        dpad_layout.addWidget(scroll_up_btn, 0, 1)
        
        # D-Pad Left
        left_btn = QPushButton("⬅️")
        left_btn.setFixedSize(80, 60)
        left_btn.setFont(QFont("Arial", 16, QFont.Bold))
        left_btn.clicked.connect(self.nav_left)
        left_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2196F3, stop:1 #1976D2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
            QPushButton:pressed { background: #1565C0; }
        """)
        dpad_layout.addWidget(left_btn, 1, 0)
        
        # Center (OK/Select)
        center_btn = QPushButton("⏺️")
        center_btn.setFixedSize(80, 60)
        center_btn.setFont(QFont("Arial", 16, QFont.Bold))
        center_btn.clicked.connect(self.nav_ok)
        center_btn.setStyleSheet("""
            QPushButton {
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 30px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
            QPushButton:pressed { background: #EF6C00; }
        """)
        dpad_layout.addWidget(center_btn, 1, 1)
        
        # D-Pad Right
        right_btn = QPushButton("➡️")
        right_btn.setFixedSize(80, 60)
        right_btn.setFont(QFont("Arial", 16, QFont.Bold))
        right_btn.clicked.connect(self.nav_right)
        right_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2196F3, stop:1 #1976D2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
            QPushButton:pressed { background: #1565C0; }
        """)
        dpad_layout.addWidget(right_btn, 1, 2)
        
        # Scroll Down
        scroll_down_btn = QPushButton("⬇️ Scroll Down")
        scroll_down_btn.setFixedHeight(45)
        scroll_down_btn.setFont(QFont("Arial", 10, QFont.Bold))
        scroll_down_btn.clicked.connect(self.scroll_down)
        scroll_down_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
            QPushButton:pressed { background: #3d8b40; }
        """)
        dpad_layout.addWidget(scroll_down_btn, 2, 1)
        
        scroll_layout.addWidget(dpad_group)
        
        # === 2. BOTTOM NAVIGATION ===
        nav_group = QGroupBox("🧭 Bottom Navigation")
        nav_group.setFont(QFont("Arial", 11, QFont.Bold))
        nav_layout = QHBoxLayout(nav_group)
        nav_layout.setSpacing(10)
        
        home_btn = QPushButton("🏠 Home")
        home_btn.setFixedHeight(50)
        home_btn.setFont(QFont("Arial", 12, QFont.Bold))
        home_btn.clicked.connect(self.nav_home)
        home_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
            QPushButton:pressed { background: #6A1B9A; }
        """)
        nav_layout.addWidget(home_btn)
        
        back_btn = QPushButton("⬅️ Back")
        back_btn.setFixedHeight(50)
        back_btn.setFont(QFont("Arial", 12, QFont.Bold))
        back_btn.clicked.connect(self.nav_back)
        back_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
            QPushButton:pressed { background: #6A1B9A; }
        """)
        nav_layout.addWidget(back_btn)
        
        recent_btn = QPushButton("📋 Recent")
        recent_btn.setFixedHeight(50)
        recent_btn.setFont(QFont("Arial", 12, QFont.Bold))
        recent_btn.clicked.connect(self.nav_recent)
        recent_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
            QPushButton:pressed { background: #6A1B9A; }
        """)
        nav_layout.addWidget(recent_btn)
        
        scroll_layout.addWidget(nav_group)
        
        # === 3. RECENT APPS ACTIONS ===
        recent_group = QGroupBox("📱 Recent Apps Actions")
        recent_group.setFont(QFont("Arial", 11, QFont.Bold))
        recent_layout = QHBoxLayout(recent_group)
        recent_layout.setSpacing(10)
        
        close_all_btn = QPushButton("❌ Close All")
        close_all_btn.setFixedHeight(45)
        close_all_btn.setFont(QFont("Arial", 11, QFont.Bold))
        close_all_btn.clicked.connect(self.close_all_recent)
        close_all_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
            QPushButton:pressed { background: #c62828; }
        """)
        recent_layout.addWidget(close_all_btn)
        
        pin_btn = QPushButton("📌 Pin App")
        pin_btn.setFixedHeight(45)
        pin_btn.setFont(QFont("Arial", 11, QFont.Bold))
        pin_btn.clicked.connect(self.pin_app)
        pin_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
            QPushButton:pressed { background: #EF6C00; }
        """)
        recent_layout.addWidget(pin_btn)
        
        unpin_btn = QPushButton("📌❌ Unpin")
        unpin_btn.setFixedHeight(45)
        unpin_btn.setFont(QFont("Arial", 11, QFont.Bold))
        unpin_btn.clicked.connect(self.unpin_app)
        unpin_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
            QPushButton:pressed { background: #455A64; }
        """)
        recent_layout.addWidget(unpin_btn)
        
        scroll_layout.addWidget(recent_group)
        
        # === 4. NOTIFICATION BAR ===
        notif_group = QGroupBox("🔔 Notification Bar")
        notif_group.setFont(QFont("Arial", 11, QFont.Bold))
        notif_layout = QHBoxLayout(notif_group)
        notif_layout.setSpacing(10)
        
        open_notif_btn = QPushButton("🔔 Open Notification")
        open_notif_btn.setFixedHeight(45)
        open_notif_btn.setFont(QFont("Arial", 11, QFont.Bold))
        open_notif_btn.clicked.connect(self.open_notification)
        open_notif_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #00BCD4, stop:1 #0097A7);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #0097A7; }
            QPushButton:pressed { background: #00838F; }
        """)
        notif_layout.addWidget(open_notif_btn)
        
        close_notif_btn = QPushButton("❌ Close Notification")
        close_notif_btn.setFixedHeight(45)
        close_notif_btn.setFont(QFont("Arial", 11, QFont.Bold))
        close_notif_btn.clicked.connect(self.close_notification)
        close_notif_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
            QPushButton:pressed { background: #c62828; }
        """)
        notif_layout.addWidget(close_notif_btn)
        
        scroll_layout.addWidget(notif_group)
        
        # === 5. LOCK/WAKE CONTROL ===
        lock_group = QGroupBox("🔒 Lock & Wake Control")
        lock_group.setFont(QFont("Arial", 11, QFont.Bold))
        lock_layout = QHBoxLayout(lock_group)
        lock_layout.setSpacing(10)
        
        lock_btn = QPushButton("🔒 Lock Screen")
        lock_btn.setFixedHeight(45)
        lock_btn.setFont(QFont("Arial", 11, QFont.Bold))
        lock_btn.clicked.connect(self.lock_screen)
        lock_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3F51B5, stop:1 #303F9F);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #303F9F; }
            QPushButton:pressed { background: #283593; }
        """)
        lock_layout.addWidget(lock_btn)
        
        wake_btn = QPushButton("🔓 Wake/Unlock")
        wake_btn.setFixedHeight(45)
        wake_btn.setFont(QFont("Arial", 11, QFont.Bold))
        wake_btn.clicked.connect(self.wake_screen)
        wake_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
            QPushButton:pressed { background: #3d8b40; }
        """)
        lock_layout.addWidget(wake_btn)
        
        scroll_layout.addWidget(lock_group)
        
        # === 6. VOLUME CONTROL ===
        volume_group = QGroupBox("🔊 Volume Control")
        volume_group.setFont(QFont("Arial", 11, QFont.Bold))
        volume_layout = QVBoxLayout(volume_group)
        volume_layout.setSpacing(8)
        
        # Volume slider
        vol_slider_layout = QHBoxLayout()
        vol_slider_layout.addWidget(QLabel("🔊 Volume:"))
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(70)
        self.volume_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                border: 1px solid #999;
                height: 8px;
                background: white;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #2196F3;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
        """)
        vol_slider_layout.addWidget(self.volume_slider)
        self.volume_label = QLabel("70%")
        self.volume_label.setFont(QFont("Arial", 10, QFont.Bold))
        self.volume_label.setFixedWidth(50)
        vol_slider_layout.addWidget(self.volume_label)
        self.volume_slider.valueChanged.connect(lambda v: self.volume_label.setText(f"{v}%"))
        
        volume_layout.addLayout(vol_slider_layout)
        
        # Volume buttons
        vol_btn_layout = QHBoxLayout()
        vol_up_btn = QPushButton("🔊 Vol Up")
        vol_up_btn.setFixedHeight(40)
        vol_up_btn.setFont(QFont("Arial", 10, QFont.Bold))
        vol_up_btn.clicked.connect(self.vol_up)
        vol_up_btn.setStyleSheet("QPushButton { background: #4CAF50; color: white; border-radius: 6px; font-weight: bold; }")
        vol_btn_layout.addWidget(vol_up_btn)
        
        mute_btn = QPushButton("🔇 Mute")
        mute_btn.setFixedHeight(40)
        mute_btn.setFont(QFont("Arial", 10, QFont.Bold))
        mute_btn.setCheckable(True)
        mute_btn.clicked.connect(self.mute_toggle)
        mute_btn.setStyleSheet("""
            QPushButton { background: #607D8B; color: white; border-radius: 6px; font-weight: bold; }
            QPushButton:checked { background: #f44336; }
        """)
        vol_btn_layout.addWidget(mute_btn)
        
        vol_down_btn = QPushButton("🔉 Vol Down")
        vol_down_btn.setFixedHeight(40)
        vol_down_btn.setFont(QFont("Arial", 10, QFont.Bold))
        vol_down_btn.clicked.connect(self.vol_down)
        vol_down_btn.setStyleSheet("QPushButton { background: #FF9800; color: white; border-radius: 6px; font-weight: bold; }")
        vol_btn_layout.addWidget(vol_down_btn)
        
        volume_layout.addLayout(vol_btn_layout)
        
        scroll_layout.addWidget(volume_group)
        
        # === 7. SCREEN ALWAYS ON ===
        screen_on_group = QGroupBox("☀️ Screen Wake Lock")
        screen_on_group.setFont(QFont("Arial", 11, QFont.Bold))
        screen_on_layout = QVBoxLayout(screen_on_group)
        
        self.screen_always_on_toggle = QPushButton("☀️ Screen Always On: OFF")
        self.screen_always_on_toggle.setFixedHeight(50)
        self.screen_always_on_toggle.setFont(QFont("Arial", 12, QFont.Bold))
        self.screen_always_on_toggle.setCheckable(True)
        self.screen_always_on_toggle.clicked.connect(self.toggle_screen_always_on)
        self.screen_always_on_toggle.setStyleSheet("""
            QPushButton {
                background: #607D8B;
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:checked {
                background: #4CAF50;
            }
        """)
        screen_on_layout.addWidget(self.screen_always_on_toggle)
        
        scroll_layout.addWidget(screen_on_group)
        
        # === 8. SCREENSHOT ===
        screenshot_btn = QPushButton("📸 Take Screenshot")
        screenshot_btn.setFixedHeight(50)
        screenshot_btn.setFont(QFont("Arial", 12, QFont.Bold))
        screenshot_btn.clicked.connect(self.screenshot)
        screenshot_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E91E63, stop:1 #C2185B);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #C2185B; }
            QPushButton:pressed { background: #AD1457; }
        """)
        scroll_layout.addWidget(screenshot_btn)
        
        # === 9. CUSTOM COORDINATE TAP ===
        tap_group = QGroupBox("📍 Custom Coordinate Tap")
        tap_group.setFont(QFont("Arial", 11, QFont.Bold))
        tap_layout = QGridLayout(tap_group)
        tap_layout.setSpacing(8)
        
        tap_layout.addWidget(QLabel("X:"), 0, 0)
        self.tap_x_input = QLineEdit("540")
        self.tap_x_input.setFixedWidth(100)
        self.tap_x_input.setStyleSheet("QLineEdit { padding: 8px; border: 2px solid #2196F3; border-radius: 5px; font-size: 12px; }")
        tap_layout.addWidget(self.tap_x_input, 0, 1)
        
        tap_layout.addWidget(QLabel("Y:"), 0, 2)
        self.tap_y_input = QLineEdit("960")
        self.tap_y_input.setFixedWidth(100)
        self.tap_y_input.setStyleSheet("QLineEdit { padding: 8px; border: 2px solid #2196F3; border-radius: 5px; font-size: 12px; }")
        tap_layout.addWidget(self.tap_y_input, 0, 3)
        
        tap_btn = QPushButton("🎯 TAP")
        tap_btn.setFixedHeight(40)
        tap_btn.setFont(QFont("Arial", 11, QFont.Bold))
        tap_btn.clicked.connect(self.custom_tap)
        tap_btn.setStyleSheet("QPushButton { background: #2196F3; color: white; border-radius: 6px; font-weight: bold; }")
        tap_layout.addWidget(tap_btn, 0, 4)
        
        # Repeat controls
        tap_layout.addWidget(QLabel("🔄 Repeat:"), 1, 0)
        self.tap_repeat_spin = QSpinBox()
        self.tap_repeat_spin.setRange(1, 100)
        self.tap_repeat_spin.setValue(1)
        self.tap_repeat_spin.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        tap_layout.addWidget(self.tap_repeat_spin, 1, 1)
        
        tap_layout.addWidget(QLabel("times"), 1, 2)
        
        start_tap_btn = QPushButton("▶️ Start")
        start_tap_btn.setFixedHeight(40)
        start_tap_btn.setFont(QFont("Arial", 11, QFont.Bold))
        start_tap_btn.clicked.connect(self.start_custom_tap)
        start_tap_btn.setStyleSheet("QPushButton { background: #4CAF50; color: white; border-radius: 6px; font-weight: bold; }")
        tap_layout.addWidget(start_tap_btn, 1, 4)
        
        scroll_layout.addWidget(tap_group)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_system_tab(self) -> QWidget:
        """Tab 2: System Controls - Clean GUI"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("⚙️ System Controls")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === 1. NETWORK & LOCATION ===
        network_group = QGroupBox("📶 Network & Location")
        network_group.setFont(QFont("Arial", 11, QFont.Bold))
        network_layout = QGridLayout(network_group)
        network_layout.setSpacing(10)
        
        # Flight Mode
        self.flight_btn = QPushButton("✈️ Flight Mode: OFF")
        self.flight_btn.setCheckable(True)
        self.flight_btn.setFixedHeight(50)
        self.flight_btn.setFont(QFont("Arial", 11, QFont.Bold))
        self.flight_btn.clicked.connect(self.toggle_flight_mode)
        self.flight_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF5722, stop:1 #E64A19);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #E64A19; }
            QPushButton:pressed { background: #D84315; }
        """)
        network_layout.addWidget(self.flight_btn, 0, 0)
        
        # Location GPS
        self.location_btn = QPushButton("📍 Location: ON")
        self.location_btn.setCheckable(True)
        self.location_btn.setChecked(True)
        self.location_btn.setFixedHeight(50)
        self.location_btn.setFont(QFont("Arial", 11, QFont.Bold))
        self.location_btn.clicked.connect(self.toggle_location)
        self.location_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
            QPushButton:pressed { background: #3d8b40; }
        """)
        network_layout.addWidget(self.location_btn, 0, 1)
        
        scroll_layout.addWidget(network_group)

        # === 1b. NEKOBOX QR (SOCKS5 — scan on phone) ===
        nekobox_group = QGroupBox("📱 NekoBox QR (SOCKS5 — phone scan only)")
        nekobox_group.setFont(QFont("Arial", 11, QFont.Bold))
        nekobox_layout = QVBoxLayout(nekobox_group)
        nekobox_layout.setSpacing(8)
        nekobox_hint = QLabel(
            "One line = one QR. Format: host:port:username:password  (Smartproxy). "
            "Paste list or Load .txt → Generate → Open folder → on phone: NekoBox → + → Scan QR."
        )
        nekobox_hint.setWordWrap(True)
        nekobox_hint.setFont(QFont("Arial", 9))
        nekobox_layout.addWidget(nekobox_hint)
        self.nekobox_lines_edit = QPlainTextEdit()
        self.nekobox_lines_edit.setPlaceholderText(
            "us.smartproxy.net:3121:user_session-abc:your_password\n(one proxy per line)"
        )
        self.nekobox_lines_edit.setMinimumHeight(120)
        self.nekobox_lines_edit.setMaximumHeight(220)
        nekobox_layout.addWidget(self.nekobox_lines_edit)
        nekobox_dir_row = QHBoxLayout()
        nekobox_dir_row.addWidget(QLabel("Output folder:"))
        _mobile_dir = os.path.dirname(os.path.abspath(__file__))
        self.nekobox_out_dir = QLineEdit(os.path.join(_mobile_dir, "nekobox_qr_out"))
        nekobox_dir_row.addWidget(self.nekobox_out_dir, 1)
        nekobox_browse_out = QPushButton("📂 Browse…")
        nekobox_browse_out.setFixedHeight(36)
        nekobox_browse_out.clicked.connect(self._nekobox_browse_out_dir)
        nekobox_dir_row.addWidget(nekobox_browse_out)
        nekobox_layout.addLayout(nekobox_dir_row)
        nekobox_btn_row = QHBoxLayout()
        nekobox_load = QPushButton("📄 Load from .txt")
        nekobox_load.setFixedHeight(40)
        nekobox_load.clicked.connect(self._nekobox_load_proxy_file)
        nekobox_btn_row.addWidget(nekobox_load)
        nekobox_gen = QPushButton("✅ Generate QR PNGs")
        nekobox_gen.setFixedHeight(40)
        nekobox_gen.setFont(QFont("Arial", 10, QFont.Bold))
        nekobox_gen.setStyleSheet(
            "QPushButton { background: #1565C0; color: white; border-radius: 6px; font-weight: bold; }"
            "QPushButton:hover { background: #0D47A1; }"
        )
        nekobox_gen.clicked.connect(self._nekobox_generate_qr_pngs)
        nekobox_btn_row.addWidget(nekobox_gen)
        nekobox_open = QPushButton("📂 Open folder")
        nekobox_open.setFixedHeight(40)
        nekobox_open.clicked.connect(self._nekobox_open_output_folder)
        nekobox_btn_row.addWidget(nekobox_open)
        nekobox_layout.addLayout(nekobox_btn_row)
        scroll_layout.addWidget(nekobox_group)

        # === 1c. ADVANCED PROXY AUDIT (no terminal needed) ===
        audit_group = QGroupBox("🧪 Advanced Proxy Audit (No terminal)")
        audit_group.setFont(QFont("Arial", 11, QFont.Bold))
        audit_layout = QVBoxLayout(audit_group)
        audit_layout.setSpacing(8)
        audit_hint = QLabel(
            "Proxy test + clean list. Input format: host:port:username:password "
            "(one per line). Creates working/bad/best + JSON report."
        )
        audit_hint.setWordWrap(True)
        audit_hint.setFont(QFont("Arial", 9))
        audit_layout.addWidget(audit_hint)

        audit_in_row = QHBoxLayout()
        audit_in_row.addWidget(QLabel("Input file:"))
        self.proxy_audit_input = QLineEdit(os.path.join(_mobile_dir, "proxy.txt"))
        audit_in_row.addWidget(self.proxy_audit_input, 1)
        audit_pick_in = QPushButton("📄 Browse…")
        audit_pick_in.setFixedHeight(34)
        audit_pick_in.clicked.connect(self._proxy_audit_browse_input)
        audit_in_row.addWidget(audit_pick_in)
        audit_layout.addLayout(audit_in_row)

        audit_out_row = QHBoxLayout()
        audit_out_row.addWidget(QLabel("Output folder:"))
        self.proxy_audit_out = QLineEdit(os.path.join(_mobile_dir, "proxy_audit_out"))
        audit_out_row.addWidget(self.proxy_audit_out, 1)
        audit_pick_out = QPushButton("📂 Browse…")
        audit_pick_out.setFixedHeight(34)
        audit_pick_out.clicked.connect(self._proxy_audit_browse_output)
        audit_out_row.addWidget(audit_pick_out)
        audit_layout.addLayout(audit_out_row)

        opts_row = QHBoxLayout()
        opts_row.addWidget(QLabel("Threads:"))
        self.proxy_audit_threads = QSpinBox()
        self.proxy_audit_threads.setRange(20, 200)
        self.proxy_audit_threads.setValue(30)
        opts_row.addWidget(self.proxy_audit_threads)
        opts_row.addWidget(QLabel("Timeout (s):"))
        self.proxy_audit_timeout = QSpinBox()
        self.proxy_audit_timeout.setRange(3, 60)
        self.proxy_audit_timeout.setValue(10)
        opts_row.addWidget(self.proxy_audit_timeout)
        opts_row.addWidget(QLabel("Max latency (ms):"))
        self.proxy_audit_max_latency = QSpinBox()
        self.proxy_audit_max_latency.setRange(500, 20000)
        self.proxy_audit_max_latency.setValue(3000)
        opts_row.addWidget(self.proxy_audit_max_latency)
        self.proxy_audit_fast_mode = QCheckBox("Fast mode (skip risk API)")
        self.proxy_audit_fast_mode.setChecked(True)
        self.proxy_audit_fast_mode.setToolTip("Faster results. Turns off ip-api risk lookups.")
        opts_row.addWidget(self.proxy_audit_fast_mode)
        self.proxy_audit_dedupe_ip = QCheckBox("Unique exit IP only")
        self.proxy_audit_dedupe_ip.setChecked(False)
        self.proxy_audit_dedupe_ip.setToolTip("If ON: keeps one proxy per exit IP (can reduce results a lot).")
        opts_row.addWidget(self.proxy_audit_dedupe_ip)
        opts_row.addStretch()
        audit_layout.addLayout(opts_row)

        audit_btn_row = QHBoxLayout()
        self.proxy_audit_run_btn = QPushButton("✅ Start Audit")
        self.proxy_audit_run_btn.setFixedHeight(40)
        self.proxy_audit_run_btn.setFont(QFont("Arial", 10, QFont.Bold))
        self.proxy_audit_run_btn.setStyleSheet(
            "QPushButton { background: #2E7D32; color: white; border-radius: 6px; font-weight: bold; }"
            "QPushButton:hover { background: #1B5E20; }"
        )
        self.proxy_audit_run_btn.clicked.connect(self._proxy_audit_run_from_ui)
        audit_btn_row.addWidget(self.proxy_audit_run_btn)
        audit_open = QPushButton("📂 Open output")
        audit_open.setFixedHeight(40)
        audit_open.clicked.connect(self._proxy_audit_open_output)
        audit_btn_row.addWidget(audit_open)
        audit_layout.addLayout(audit_btn_row)

        self.proxy_audit_status_lbl = QLabel("Status: Idle")
        self.proxy_audit_status_lbl.setStyleSheet("color:#37474F; font-size:10px;")
        audit_layout.addWidget(self.proxy_audit_status_lbl)
        scroll_layout.addWidget(audit_group)
        
        # === 2. DISPLAY & NOTIFICATIONS ===
        display_group = QGroupBox("☀️ Display & Notifications")
        display_group.setFont(QFont("Arial", 11, QFont.Bold))
        display_layout = QVBoxLayout(display_group)
        display_layout.setSpacing(10)
        
        # Brightness Slider
        brightness_layout = QHBoxLayout()
        brightness_layout.addWidget(QLabel("☀️ Brightness:"))
        self.brightness_slider = QSlider(Qt.Horizontal)
        self.brightness_slider.setMinimum(0)
        self.brightness_slider.setMaximum(255)
        self.brightness_slider.setValue(180)
        self.brightness_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                border: 1px solid #999;
                height: 8px;
                background: white;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #FF9800;
                width: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
        """)
        brightness_layout.addWidget(self.brightness_slider)
        self.brightness_label = QLabel("70%")
        self.brightness_label.setFont(QFont("Arial", 10, QFont.Bold))
        self.brightness_label.setFixedWidth(50)
        brightness_layout.addWidget(self.brightness_label)
        self.brightness_slider.valueChanged.connect(lambda v: self.brightness_label.setText(f"{int(v/255*100)}%"))
        display_layout.addLayout(brightness_layout)
        
        # Apply brightness button
        apply_brightness_btn = QPushButton("✅ Apply Brightness")
        apply_brightness_btn.setFixedHeight(45)
        apply_brightness_btn.setFont(QFont("Arial", 11, QFont.Bold))
        apply_brightness_btn.clicked.connect(self.apply_brightness)
        apply_brightness_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
            QPushButton:pressed { background: #EF6C00; }
        """)
        display_layout.addWidget(apply_brightness_btn)
        
        # Do Not Disturb
        dnd_btn = QPushButton("🔕 Toggle Do Not Disturb")
        dnd_btn.setFixedHeight(50)
        dnd_btn.setFont(QFont("Arial", 11, QFont.Bold))
        dnd_btn.setCheckable(True)
        dnd_btn.clicked.connect(self.toggle_dnd)
        dnd_btn.setStyleSheet("""
            QPushButton {
                background: #607D8B;
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:checked {
                background: #FF5722;
            }
        """)
        display_layout.addWidget(dnd_btn)

        # Battery Saver
        self.battery_saver_btn = QPushButton("🔋 Battery Saver: OFF")
        self.battery_saver_btn.setFixedHeight(45)
        self.battery_saver_btn.setFont(QFont("Arial", 11, QFont.Bold))
        self.battery_saver_btn.setCheckable(True)
        self.battery_saver_btn.clicked.connect(self.toggle_battery_saver)
        self.battery_saver_btn.setStyleSheet("""
            QPushButton {
                background: #6D4C41;
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:checked {
                background: #4E342E;
            }
        """)
        display_layout.addWidget(self.battery_saver_btn)

        # Screen timeout never (keep display awake)
        self.screen_timeout_never_btn = QPushButton("🕒 Screen Timeout Never: OFF")
        self.screen_timeout_never_btn.setFixedHeight(45)
        self.screen_timeout_never_btn.setFont(QFont("Arial", 11, QFont.Bold))
        self.screen_timeout_never_btn.setCheckable(True)
        self.screen_timeout_never_btn.clicked.connect(self.toggle_screen_timeout_never)
        self.screen_timeout_never_btn.setStyleSheet("""
            QPushButton {
                background: #5E35B1;
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:checked {
                background: #4527A0;
            }
        """)
        display_layout.addWidget(self.screen_timeout_never_btn)
        
        scroll_layout.addWidget(display_group)
        
        # === 3. QUICK ACCESS ===
        quick_group = QGroupBox("⚙️ Quick Access")
        quick_group.setFont(QFont("Arial", 11, QFont.Bold))
        quick_layout = QVBoxLayout(quick_group)
        quick_layout.setSpacing(10)

        # Open Phone Settings
        settings_btn = QPushButton("⚙️ Open Phone Settings")
        settings_btn.setFixedHeight(50)
        settings_btn.setFont(QFont("Arial", 11, QFont.Bold))
        settings_btn.clicked.connect(self.open_settings)
        settings_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
            QPushButton:pressed { background: #455A64; }
        """)
        quick_layout.addWidget(settings_btn)
        
        scroll_layout.addWidget(quick_group)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_wireless_tab(self) -> QWidget:
        """Tab 3: Wireless Control"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)
        
        title = QLabel("📶 Wireless Control (ADB over WiFi)")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 10px;")
        layout.addWidget(title)
        
        # WiFi connection controls
        wifi_group = QGroupBox("WiFi ADB Connection")
        wifi_group.setFont(QFont("Arial", 10, QFont.Bold))
        wifi_layout = QVBoxLayout(wifi_group)
        
        # Port input
        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("Port:"))
        self.wifi_port_input = QLineEdit("5555")
        self.wifi_port_input.setFixedWidth(100)
        port_layout.addWidget(self.wifi_port_input)
        port_layout.addStretch()
        wifi_layout.addLayout(port_layout)

        # Manual pair/connect (Android wireless debugging code flow)
        pair_layout = QGridLayout()
        pair_layout.addWidget(QLabel("Pair host:port"), 0, 0)
        self.wifi_pair_host_input = QLineEdit()
        self.wifi_pair_host_input.setPlaceholderText("192.168.1.10:37143")
        pair_layout.addWidget(self.wifi_pair_host_input, 0, 1)
        pair_layout.addWidget(QLabel("Pair code"), 0, 2)
        self.wifi_pair_code_input = QLineEdit()
        self.wifi_pair_code_input.setPlaceholderText("123456")
        self.wifi_pair_code_input.setMaxLength(12)
        pair_layout.addWidget(self.wifi_pair_code_input, 0, 3)
        pair_btn = QPushButton("🔐 Pair")
        pair_btn.clicked.connect(self.pair_wifi_debugging)
        pair_layout.addWidget(pair_btn, 0, 4)

        pair_layout.addWidget(QLabel("Connect endpoint"), 1, 0)
        self.wifi_connect_host_input = QLineEdit()
        self.wifi_connect_host_input.setPlaceholderText("192.168.1.10:5555")
        pair_layout.addWidget(self.wifi_connect_host_input, 1, 1, 1, 3)
        connect_one_btn = QPushButton("📶 Connect endpoint")
        connect_one_btn.clicked.connect(self.connect_wifi_endpoint_manual)
        pair_layout.addWidget(connect_one_btn, 1, 4)
        wifi_layout.addLayout(pair_layout)
        
        # WiFi buttons
        btn_layout = QHBoxLayout()
        
        connect_btn = QPushButton("📶 Connect All to WiFi")
        connect_btn.clicked.connect(self.connect_wifi_all)
        connect_btn.setStyleSheet("QPushButton { background: #4CAF50; color: white; padding: 10px; border-radius: 5px; font-weight: bold; }")
        btn_layout.addWidget(connect_btn)
        
        disconnect_btn = QPushButton("❌ Disconnect All WiFi")
        disconnect_btn.clicked.connect(self.disconnect_wifi_all)
        disconnect_btn.setStyleSheet("QPushButton { background: #f44336; color: white; padding: 10px; border-radius: 5px; font-weight: bold; }")
        btn_layout.addWidget(disconnect_btn)
        
        wifi_layout.addLayout(btn_layout)
        
        # Auto-reconnect checkbox
        self.auto_reconnect_check = QCheckBox("Auto-reconnect on disconnect")
        self.auto_reconnect_check.setChecked(True)
        wifi_layout.addWidget(self.auto_reconnect_check)
        
        layout.addWidget(wifi_group)
        
        # Connected devices list
        connected_group = QGroupBox("Connected WiFi Devices")
        connected_group.setFont(QFont("Arial", 10, QFont.Bold))
        connected_layout = QVBoxLayout(connected_group)
        
        self.wifi_devices_list = QTextEdit()
        self.wifi_devices_list.setReadOnly(True)
        self.wifi_devices_list.setStyleSheet("QTextEdit { background: #f5f5f5; font-family: monospace; }")
        connected_layout.addWidget(self.wifi_devices_list)
        
        layout.addWidget(connected_group)
        layout.addStretch()
        
        return tab
    
    def create_youtube_tab(self) -> QWidget:
        """Tab 4: YouTube Automation - Complete GUI with anti-detection"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("🎬 YouTube Automation")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === QUICK SEARCH (always visible at top) ===
        quick_search_group = QGroupBox("🔎 Quick search — keyword + Search")
        quick_search_group.setFont(QFont("Arial", 11, QFont.Bold))
        quick_search_layout = QHBoxLayout(quick_search_group)
        self.yt_quick_search = QLineEdit()
        self.yt_quick_search.setPlaceholderText("Type keyword here, then press Search or Enter…")
        self.yt_quick_search.setMinimumHeight(40)
        self.yt_quick_search.setStyleSheet(
            "QLineEdit { padding: 10px 12px; font-size: 14px; border: 2px solid #E91E63; border-radius: 6px; }"
        )
        self.yt_quick_search.returnPressed.connect(self.yt_quick_search_run)
        quick_search_layout.addWidget(self.yt_quick_search, 1)
        yt_quick_btn = QPushButton("🔍 Search Only")
        yt_quick_btn.setMinimumHeight(44)
        yt_quick_btn.setFont(QFont("Arial", 11, QFont.Bold))
        yt_quick_btn.setStyleSheet(
            "QPushButton { background: #E91E63; color: white; padding: 10px 18px; border-radius: 6px; font-weight: bold; }"
            "QPushButton:hover { background: #C2185B; }"
        )
        yt_quick_btn.clicked.connect(self.yt_quick_search_run)
        quick_search_layout.addWidget(yt_quick_btn)
        scroll_layout.addWidget(quick_search_group)
        
        # Keyevent row (no coordinates — system handles key)
        keyev_yt = QGroupBox("⌨ Invisible keys (ADB keyevent)")
        keyev_yt.setFont(QFont("Arial", 10, QFont.Bold))
        keyev_yt_l = QHBoxLayout(keyev_yt)
        b_k_search = QPushButton("Search (84)")
        b_k_search.setToolTip("KEYCODE_SEARCH — opens search in many apps")
        b_k_search.clicked.connect(self.yt_keyevent_search)
        b_k_pp = QPushButton("Play / Pause (85)")
        b_k_pp.setToolTip("KEYCODE_MEDIA_PLAY_PAUSE")
        b_k_pp.clicked.connect(self.yt_keyevent_media_play_pause)
        b_k_mute = QPushButton("Mute (164)")
        b_k_mute.setToolTip("KEYCODE_VOLUME_MUTE")
        b_k_mute.clicked.connect(self.yt_keyevent_mute)
        for b in (b_k_search, b_k_pp, b_k_mute):
            b.setMinimumHeight(36)
            b.setFont(QFont("Arial", 9, QFont.Bold))
            keyev_yt_l.addWidget(b)
        scroll_layout.addWidget(keyev_yt)
        
        # === SECTION 1: YOUTUBE CONTROL ===
        yt_control_group = QGroupBox("🎬 YouTube Control")
        yt_control_group.setFont(QFont("Arial", 11, QFont.Bold))
        yt_control_layout = QGridLayout(yt_control_group)
        yt_control_layout.setSpacing(10)
        
        open_yt_btn = QPushButton("🎬 Open YouTube")
        open_yt_btn.setFixedHeight(45)
        open_yt_btn.setFont(QFont("Arial", 10, QFont.Bold))
        open_yt_btn.clicked.connect(self.yt_open)
        open_yt_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        yt_control_layout.addWidget(open_yt_btn, 0, 0)
        
        kill_yt_btn = QPushButton("💀 Kill YouTube")
        kill_yt_btn.setFixedHeight(45)
        kill_yt_btn.setFont(QFont("Arial", 10, QFont.Bold))
        kill_yt_btn.clicked.connect(self.yt_kill)
        kill_yt_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        yt_control_layout.addWidget(kill_yt_btn, 0, 1)
        
        clear_cache_btn = QPushButton("📦 Clear Cache")
        clear_cache_btn.setFixedHeight(45)
        clear_cache_btn.setFont(QFont("Arial", 10, QFont.Bold))
        clear_cache_btn.clicked.connect(self.yt_clear_cache)
        clear_cache_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        yt_control_layout.addWidget(clear_cache_btn, 1, 0, 1, 2)
        
        scroll_layout.addWidget(yt_control_group)
        
        # === SECTION 2: SEARCH & WATCH ===
        search_group = QGroupBox("🔍 Search & Watch")
        search_group.setFont(QFont("Arial", 11, QFont.Bold))
        search_layout = QVBoxLayout(search_group)
        search_layout.setSpacing(10)
        
        # Keyword input
        keyword_layout = QHBoxLayout()
        keyword_layout.addWidget(QLabel("🔍 Keyword:"))
        self.yt_keyword_input = QLineEdit()
        self.yt_keyword_input.setPlaceholderText("Enter search keyword...")
        self.yt_keyword_input.setStyleSheet("QLineEdit { padding: 8px; border: 2px solid #2196F3; border-radius: 5px; font-size: 12px; }")
        keyword_layout.addWidget(self.yt_keyword_input)
        search_layout.addLayout(keyword_layout)
        
        # URL input
        url_layout = QHBoxLayout()
        url_layout.addWidget(QLabel("🎯 URL:"))
        self.yt_url_input = QLineEdit()
        self.yt_url_input.setPlaceholderText("https://youtube.com/watch?v=...")
        self.yt_url_input.setStyleSheet("QLineEdit { padding: 8px; border: 2px solid #4CAF50; border-radius: 5px; font-size: 12px; }")
        url_layout.addWidget(self.yt_url_input)
        search_layout.addLayout(url_layout)
        
        # Watch time
        watch_time_layout = QHBoxLayout()
        watch_time_layout.addWidget(QLabel("⏱️ Watch Time (sec):"))
        self.yt_watch_time = QSpinBox()
        self.yt_watch_time.setRange(10, 600)
        self.yt_watch_time.setValue(60)
        self.yt_watch_time.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        watch_time_layout.addWidget(self.yt_watch_time)
        watch_time_layout.addStretch()
        search_layout.addLayout(watch_time_layout)
        
        # Buttons
        btn_layout = QHBoxLayout()
        search_watch_btn = QPushButton("▶️ Search & Watch")
        search_watch_btn.setFixedHeight(45)
        search_watch_btn.setFont(QFont("Arial", 10, QFont.Bold))
        search_watch_btn.clicked.connect(self.yt_search_and_watch)
        search_watch_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2196F3, stop:1 #1976D2);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
        """)
        btn_layout.addWidget(search_watch_btn)
        
        watch_url_btn = QPushButton("🎯 Watch URL")
        watch_url_btn.setFixedHeight(45)
        watch_url_btn.setFont(QFont("Arial", 10, QFont.Bold))
        watch_url_btn.clicked.connect(self.yt_watch_url)
        watch_url_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
        """)
        btn_layout.addWidget(watch_url_btn)
        
        search_layout.addLayout(btn_layout)
        
        scroll_layout.addWidget(search_group)
        
        # === SECTION 3: VIDEO ACTIONS (with anti-detection) ===
        action_group = QGroupBox("👍 Video Actions (Anti-Detection)")
        action_group.setFont(QFont("Arial", 11, QFont.Bold))
        action_layout = QGridLayout(action_group)
        action_layout.setSpacing(10)
        
        like_btn = QPushButton("👍 Like Video")
        like_btn.setFixedHeight(45)
        like_btn.setFont(QFont("Arial", 10, QFont.Bold))
        like_btn.clicked.connect(self.yt_like)
        like_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        action_layout.addWidget(like_btn, 0, 0)
        
        dislike_btn = QPushButton("👎 Dislike Video")
        dislike_btn.setFixedHeight(45)
        dislike_btn.setFont(QFont("Arial", 10, QFont.Bold))
        dislike_btn.clicked.connect(self.yt_dislike)
        dislike_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
        """)
        action_layout.addWidget(dislike_btn, 0, 1)
        
        subscribe_btn = QPushButton("👤 Subscribe")
        subscribe_btn.setFixedHeight(45)
        subscribe_btn.setFont(QFont("Arial", 10, QFont.Bold))
        subscribe_btn.clicked.connect(self.yt_subscribe)
        subscribe_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        action_layout.addWidget(subscribe_btn, 1, 0)

        bell_btn = QPushButton("🔔 Bell (All)")
        bell_btn.setFixedHeight(45)
        bell_btn.setFont(QFont("Arial", 10, QFont.Bold))
        bell_btn.clicked.connect(self.yt_bell_all)
        bell_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6A1B9A, stop:1 #4A148C);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #4A148C; }
        """)
        action_layout.addWidget(bell_btn, 1, 1)
        
        skip_ad_btn = QPushButton("⏭️ Skip Ad")
        skip_ad_btn.setFixedHeight(45)
        skip_ad_btn.setFont(QFont("Arial", 10, QFont.Bold))
        skip_ad_btn.clicked.connect(self.yt_skip_ad)
        skip_ad_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        action_layout.addWidget(skip_ad_btn, 2, 0)
        
        force_144p_btn = QPushButton("📺 Force 144p")
        force_144p_btn.setFixedHeight(45)
        force_144p_btn.setFont(QFont("Arial", 10, QFont.Bold))
        force_144p_btn.clicked.connect(self.yt_force_144p)
        force_144p_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #00BCD4, stop:1 #0097A7);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #0097A7; }
        """)
        action_layout.addWidget(force_144p_btn, 3, 0)
        
        check_notif_btn = QPushButton("🔔 Check Notifications")
        check_notif_btn.setFixedHeight(45)
        check_notif_btn.setFont(QFont("Arial", 10, QFont.Bold))
        check_notif_btn.clicked.connect(self.yt_check_notifications)
        check_notif_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
        """)
        action_layout.addWidget(check_notif_btn, 3, 1)

        self.yt_low_load_check = QCheckBox("🐢 Low-load mode (slower, stable)")
        self.yt_low_load_check.setChecked(True)
        action_layout.addWidget(self.yt_low_load_check, 4, 0, 1, 2)
        
        scroll_layout.addWidget(action_group)
        
        # === SECTION 4: NAVIGATION ===
        nav_group = QGroupBox("🧭 Navigation")
        nav_group.setFont(QFont("Arial", 11, QFont.Bold))
        nav_layout = QHBoxLayout(nav_group)
        nav_layout.setSpacing(10)
        
        home_btn = QPushButton("🏠 Home")
        home_btn.setFixedHeight(45)
        home_btn.setFont(QFont("Arial", 10, QFont.Bold))
        home_btn.clicked.connect(self.yt_home)
        home_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2196F3, stop:1 #1976D2);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
        """)
        nav_layout.addWidget(home_btn)
        
        scroll_up_btn = QPushButton("⬆️ Scroll Up")
        scroll_up_btn.setFixedHeight(45)
        scroll_up_btn.setFont(QFont("Arial", 10, QFont.Bold))
        scroll_up_btn.clicked.connect(self.yt_scroll_up)
        scroll_up_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        nav_layout.addWidget(scroll_up_btn)
        
        scroll_down_btn = QPushButton("⬇️ Scroll Down")
        scroll_down_btn.setFixedHeight(45)
        scroll_down_btn.setFont(QFont("Arial", 10, QFont.Bold))
        scroll_down_btn.clicked.connect(self.yt_scroll_down)
        scroll_down_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        nav_layout.addWidget(scroll_down_btn)
        
        scroll_layout.addWidget(nav_group)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_warmup_tab(self) -> QWidget:
        """Tab 4: Channel Warmup - Keyword Pool & Notification Warmup"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("🔥 Channel Warmup")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: WARMUP TYPE ===
        warmup_type_group = QGroupBox("🔥 Warmup Type")
        warmup_type_group.setFont(QFont("Arial", 11, QFont.Bold))
        warmup_type_layout = QVBoxLayout(warmup_type_group)
        warmup_type_layout.setSpacing(10)
        
        self.warmup_type_combo = QComboBox()
        self.warmup_type_combo.addItems([
            "Keyword Search Warmup",
            "Notification Feed Warmup",
            "Mixed Warmup (Search + Feed)"
        ])
        self.warmup_type_combo.setStyleSheet("""
            QComboBox {
                padding: 10px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        warmup_type_layout.addWidget(self.warmup_type_combo)
        
        # Description
        warmup_desc = QLabel(
            "📌 <b>Keyword Search:</b> Search keywords & watch videos<br>"
            "📌 <b>Notification Feed:</b> Browse YouTube homepage & notifications<br>"
            "📌 <b>Mixed:</b> Both search + feed browsing"
        )
        warmup_desc.setWordWrap(True)
        warmup_desc.setStyleSheet("color: #666; font-size: 11px; padding: 8px; background: #f5f5f5; border-radius: 5px;")
        warmup_type_layout.addWidget(warmup_desc)
        
        scroll_layout.addWidget(warmup_type_group)
        
        # === SECTION 2: KEYWORD POOL ===
        keyword_group = QGroupBox("🔍 Keyword Pool")
        keyword_group.setFont(QFont("Arial", 11, QFont.Bold))
        keyword_layout = QVBoxLayout(keyword_group)
        keyword_layout.setSpacing(8)
        
        keyword_label = QLabel("Enter keywords (one per line):")
        keyword_label.setStyleSheet("font-size: 11px; color: #333;")
        keyword_layout.addWidget(keyword_label)
        
        self.keyword_pool_input = QTextEdit()
        self.keyword_pool_input.setPlaceholderText("python tutorial\nmachine learning\ndata science\nweb development")
        self.keyword_pool_input.setMaximumHeight(150)
        self.keyword_pool_input.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #2196F3;
                border-radius: 5px;
                font-size: 12px;
                font-family: monospace;
            }
        """)
        keyword_layout.addWidget(self.keyword_pool_input)
        
        # Keyword count
        self.keyword_count_label = QLabel("Keywords: 0")
        self.keyword_count_label.setStyleSheet("font-size: 11px; color: #666;")
        self.keyword_pool_input.textChanged.connect(
            lambda: self.keyword_count_label.setText(f"Keywords: {len([k for k in self.keyword_pool_input.toPlainText().split(chr(10)) if k.strip()])}")
        )
        keyword_layout.addWidget(self.keyword_count_label)
        
        scroll_layout.addWidget(keyword_group)
        
        # === SECTION 3: WARMUP SETTINGS ===
        settings_group = QGroupBox("⚙️ Warmup Settings")
        settings_group.setFont(QFont("Arial", 11, QFont.Bold))
        settings_layout = QGridLayout(settings_group)
        settings_layout.setSpacing(10)
        
        # Videos per keyword
        settings_layout.addWidget(QLabel("📹 Videos per keyword:"), 0, 0)
        self.warmup_videos_spin = QSpinBox()
        self.warmup_videos_spin.setRange(1, 20)
        self.warmup_videos_spin.setValue(3)
        self.warmup_videos_spin.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        settings_layout.addWidget(self.warmup_videos_spin, 0, 1)
        
        # Watch duration per video
        settings_layout.addWidget(QLabel("⏱️ Watch duration (sec):"), 1, 0)
        self.warmup_watch_time = QSpinBox()
        self.warmup_watch_time.setRange(10, 600)
        self.warmup_watch_time.setValue(60)
        self.warmup_watch_time.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        settings_layout.addWidget(self.warmup_watch_time, 1, 1)
        
        # Max keywords per session
        settings_layout.addWidget(QLabel("🔢 Max keywords/session:"), 2, 0)
        self.warmup_max_keywords = QSpinBox()
        self.warmup_max_keywords.setRange(1, 50)
        self.warmup_max_keywords.setValue(5)
        self.warmup_max_keywords.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        settings_layout.addWidget(self.warmup_max_keywords, 2, 1)
        
        # Random delay between actions
        settings_layout.addWidget(QLabel("⏸️ Delay between actions (sec):"), 3, 0)
        self.warmup_delay_spin = QSpinBox()
        self.warmup_delay_spin.setRange(3, 60)
        self.warmup_delay_spin.setValue(10)
        self.warmup_delay_spin.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        settings_layout.addWidget(self.warmup_delay_spin, 3, 1)
        
        scroll_layout.addWidget(settings_group)
        
        # === SECTION 4: ACTIONS ===
        actions_group = QGroupBox("🎮 Actions")
        actions_group.setFont(QFont("Arial", 11, QFont.Bold))
        actions_layout = QVBoxLayout(actions_group)
        actions_layout.setSpacing(10)
        
        # Start warmup button
        start_warmup_btn = QPushButton("🔥 Start Warmup")
        start_warmup_btn.setFixedHeight(55)
        start_warmup_btn.setFont(QFont("Arial", 13, QFont.Bold))
        start_warmup_btn.clicked.connect(self.start_warmup)
        start_warmup_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF5722, stop:1 #E64A19);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #E64A19; }
            QPushButton:pressed { background: #D84315; }
        """)
        actions_layout.addWidget(start_warmup_btn)
        
        # Stop warmup button
        stop_warmup_btn = QPushButton("⏹️ Stop Warmup")
        stop_warmup_btn.setFixedHeight(50)
        stop_warmup_btn.setFont(QFont("Arial", 12, QFont.Bold))
        stop_warmup_btn.clicked.connect(self.stop_warmup)
        stop_warmup_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
        """)
        actions_layout.addWidget(stop_warmup_btn)
        
        scroll_layout.addWidget(actions_group)
        
        # === SECTION 5: WARMUP STATISTICS ===
        stats_group = QGroupBox("📊 Warmup Statistics")
        stats_group.setFont(QFont("Arial", 11, QFont.Bold))
        stats_layout = QVBoxLayout(stats_group)
        stats_layout.setSpacing(8)
        
        self.warmup_stats_label = QLabel(
            "Status: Idle\n"
            "Keywords processed: 0\n"
            "Videos watched: 0\n"
            "Time elapsed: 00:00:00"
        )
        self.warmup_stats_label.setStyleSheet("""
            QLabel {
                padding: 10px;
                background: #f5f5f5;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        stats_layout.addWidget(self.warmup_stats_label)
        
        scroll_layout.addWidget(stats_group)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_apps_tab(self) -> QWidget:
        """Tab 5: Apps - Quick Launch & Management"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("📱 Apps Management")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: SOCIAL MEDIA APPS ===
        social_group = QGroupBox("💬 Social Media Apps")
        social_group.setFont(QFont("Arial", 11, QFont.Bold))
        social_layout = QGridLayout(social_group)
        social_layout.setSpacing(10)
        
        apps_social = [
            ("💬 Telegram", "org.telegram.messenger", self.open_telegram),
            ("📝 Quora", "com.quora.android", self.open_quora),
            ("💼 LinkedIn", "com.linkedin.android", self.open_linkedin),
            ("📸 Instagram", "com.instagram.android", self.open_instagram),
            ("🐦 Twitter", "com.twitter.android", self.open_twitter),
            ("📘 Facebook", "com.facebook.katana", self.open_facebook),
        ]
        
        for i, (name, package, handler) in enumerate(apps_social):
            btn = QPushButton(name)
            btn.setFixedHeight(45)
            btn.setFont(QFont("Arial", 10, QFont.Bold))
            btn.clicked.connect(handler)
            btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                    color: white;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #7B1FA2; }
            """)
            social_layout.addWidget(btn, i // 3, i % 3)
        
        scroll_layout.addWidget(social_group)
        
        # === SECTION 2: COMMUNICATION & ENTERTAINMENT ===
        comm_group = QGroupBox("📧 Communication & Entertainment")
        comm_group.setFont(QFont("Arial", 11, QFont.Bold))
        comm_layout = QGridLayout(comm_group)
        comm_layout.setSpacing(10)
        
        apps_comm = [
            ("📧 Gmail", "com.google.android.gm", self.open_gmail),
            ("🎵 TikTok", "com.zhiliaoapp.musically", self.open_tiktok),
        ]
        
        for i, (name, package, handler) in enumerate(apps_comm):
            btn = QPushButton(name)
            btn.setFixedHeight(45)
            btn.setFont(QFont("Arial", 10, QFont.Bold))
            btn.clicked.connect(handler)
            btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF5722, stop:1 #E64A19);
                    color: white;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #E64A19; }
            """)
            comm_layout.addWidget(btn, 0, i)
        
        scroll_layout.addWidget(comm_group)
        
        # === SECTION 3: APP MANAGEMENT ===
        mgmt_group = QGroupBox("📦 App Management")
        mgmt_group.setFont(QFont("Arial", 11, QFont.Bold))
        mgmt_layout = QVBoxLayout(mgmt_group)
        mgmt_layout.setSpacing(10)
        
        install_btn = QPushButton("📦 Install APK")
        install_btn.setFixedHeight(50)
        install_btn.setFont(QFont("Arial", 11, QFont.Bold))
        install_btn.clicked.connect(self.install_apk)
        install_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        mgmt_layout.addWidget(install_btn)
        
        uninstall_btn = QPushButton("🗑️ Uninstall App")
        uninstall_btn.setFixedHeight(50)
        uninstall_btn.setFont(QFont("Arial", 11, QFont.Bold))
        uninstall_btn.clicked.connect(self.uninstall_app)
        uninstall_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        mgmt_layout.addWidget(uninstall_btn)
        
        scroll_layout.addWidget(mgmt_group)
        
        # Info label
        info_label = QLabel(
            "ℹ️ <b>Note:</b> Apps must be installed on devices first.<br>"
            "Use 'Install APK' button to bulk install apps on selected phones."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #f5f5f5; border-radius: 5px;")
        scroll_layout.addWidget(info_label)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_browser_tab(self) -> QWidget:
        """Tab 6: Browser Control & Traffic Generation"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("🌐 Browser Control")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: BROWSER SELECTION ===
        browser_group = QGroupBox("🌐 Select Browser")
        browser_group.setFont(QFont("Arial", 11, QFont.Bold))
        browser_layout = QGridLayout(browser_group)
        browser_layout.setSpacing(10)
        
        browsers = [
            ("🌐 Chrome", "com.android.chrome"),
            ("🦊 Firefox", "org.mozilla.firefox"),
            ("🦁 Brave", "com.brave.browser"),
            ("🥝 Kiwi", "com.kiwibrowser.browser"),
            ("📱 Via", "mark.via.gp"),
            ("🔵 Bing", "com.microsoft.bing"),
        ]
        
        self.browser_buttons = []
        for i, (name, package) in enumerate(browsers):
            btn = QPushButton(name)
            btn.setFixedHeight(45)
            btn.setFont(QFont("Arial", 10, QFont.Bold))
            btn.clicked.connect(lambda checked, pkg=package: self.open_browser(pkg))
            btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2196F3, stop:1 #1976D2);
                    color: white;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #1976D2; }
            """)
            browser_layout.addWidget(btn, i // 3, i % 3)
            self.browser_buttons.append(btn)
        
        scroll_layout.addWidget(browser_group)
        
        # === SECTION 2: BASIC ACTIONS ===
        basic_group = QGroupBox("🎮 Basic Actions")
        basic_group.setFont(QFont("Arial", 11, QFont.Bold))
        basic_layout = QGridLayout(basic_group)
        basic_layout.setSpacing(10)
        
        basic_actions = [
            ("🔍 Google Search", self.browser_google_search),
            ("🔗 Open URL", self.browser_open_url),
            ("⬆️ Scroll Up", self.browser_scroll_up),
            ("⬅️ Go Back", self.browser_go_back),
            ("🏠 Go Home", self.browser_go_home),
            ("🔄 Refresh", self.browser_refresh),
            ("⏭️ Next Post", self.browser_next_post),
            ("⬇️ Scroll Down", self.browser_scroll_down),
        ]
        
        for i, (name, handler) in enumerate(basic_actions):
            btn = QPushButton(name)
            btn.setFixedHeight(45)
            btn.setFont(QFont("Arial", 10, QFont.Bold))
            btn.clicked.connect(handler)
            btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                    color: white;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #45a049; }
            """)
            basic_layout.addWidget(btn, i // 4, i % 4)
        
        scroll_layout.addWidget(basic_group)
        
        # === SECTION 3: CLEAR DATA ===
        clear_group = QGroupBox("🗑️ Clear Browser Data")
        clear_group.setFont(QFont("Arial", 11, QFont.Bold))
        clear_layout = QGridLayout(clear_group)
        clear_layout.setSpacing(10)
        
        clear_actions = [
            ("📝 Clear Cache", self.browser_clear_cache),
            ("🍪 Clear Cookies", self.browser_clear_cookies),
            ("📦 Clear History", self.browser_clear_history),
            ("🔒 Clear All Data", self.browser_clear_all),
        ]
        
        for i, (name, handler) in enumerate(clear_actions):
            btn = QPushButton(name)
            btn.setFixedHeight(45)
            btn.setFont(QFont("Arial", 10, QFont.Bold))
            btn.clicked.connect(handler)
            btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                    color: white;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #F57C00; }
            """)
            clear_layout.addWidget(btn, 0, i)
        
        scroll_layout.addWidget(clear_group)
        
        # === SECTION 4: TRAFFIC GENERATION ===
        traffic_group = QGroupBox("🎯 Traffic Generation")
        traffic_group.setFont(QFont("Arial", 11, QFont.Bold))
        traffic_layout = QVBoxLayout(traffic_group)
        traffic_layout.setSpacing(10)
        
        # Custom URL input
        url_label = QLabel("🌐 Enter website URL:")
        url_label.setStyleSheet("font-size: 11px; color: #333;")
        traffic_layout.addWidget(url_label)
        
        self.browser_url_input = QLineEdit()
        self.browser_url_input.setPlaceholderText("https://example.com")
        self.browser_url_input.setStyleSheet("""
            QLineEdit {
                padding: 10px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        traffic_layout.addWidget(self.browser_url_input)
        
        # Visit duration
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("⏱️ Visit duration (sec):"))
        self.browser_visit_duration = QSpinBox()
        self.browser_visit_duration.setRange(10, 300)
        self.browser_visit_duration.setValue(30)
        self.browser_visit_duration.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        duration_layout.addWidget(self.browser_visit_duration)
        traffic_layout.addLayout(duration_layout)
        
        # Search & Visit button
        search_visit_btn = QPushButton("🎯 Search & Visit (Google → Click Result)")
        search_visit_btn.setFixedHeight(50)
        search_visit_btn.setFont(QFont("Arial", 11, QFont.Bold))
        search_visit_btn.clicked.connect(self.browser_search_and_visit)
        search_visit_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
        """)
        traffic_layout.addWidget(search_visit_btn)
        
        # Visit URL button
        visit_url_btn = QPushButton("🔗 Visit Custom URL")
        visit_url_btn.setFixedHeight(50)
        visit_url_btn.setFont(QFont("Arial", 11, QFont.Bold))
        visit_url_btn.clicked.connect(self.browser_visit_custom_url)
        visit_url_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #E91E63, stop:1 #C2185B);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #C2185B; }
        """)
        traffic_layout.addWidget(visit_url_btn)
        
        # Visited URLs tracker
        visited_label = QLabel("📊 Recently Visited URLs:")
        visited_label.setStyleSheet("font-size: 11px; color: #333; font-weight: bold;")
        traffic_layout.addWidget(visited_label)
        
        self.visited_urls_display = QTextEdit()
        self.visited_urls_display.setReadOnly(True)
        self.visited_urls_display.setMaximumHeight(100)
        self.visited_urls_display.setPlaceholderText("Visited URLs will appear here...")
        self.visited_urls_display.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #4CAF50;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        traffic_layout.addWidget(self.visited_urls_display)
        
        scroll_layout.addWidget(traffic_group)
        
        # === SECTION 5: ANTI-DETECTION SETTINGS ===
        antidetect_group = QGroupBox("🛡️ Anti-Detection Settings")
        antidetect_group.setFont(QFont("Arial", 11, QFont.Bold))
        antidetect_layout = QVBoxLayout(antidetect_group)
        antidetect_layout.setSpacing(10)
        
        # Random User Agent
        self.ua_checkbox = QCheckBox("🎭 Random User Agent (Rotate per visit)")
        self.ua_checkbox.setChecked(True)
        self.ua_checkbox.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        antidetect_layout.addWidget(self.ua_checkbox)
        
        # Random Delays
        self.delay_checkbox = QCheckBox("⏸️ Random Delays (5-25 seconds between actions)")
        self.delay_checkbox.setChecked(True)
        self.delay_checkbox.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        antidetect_layout.addWidget(self.delay_checkbox)
        
        # Random Coordinates
        self.coords_checkbox = QCheckBox("🖱️ Random Coordinates (±15 pixels variation)")
        self.coords_checkbox.setChecked(True)
        self.coords_checkbox.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        antidetect_layout.addWidget(self.coords_checkbox)
        
        # Human-like Scrolling
        self.scroll_checkbox = QCheckBox("📱 Human-like Scrolling (Random speed & distance)")
        self.scroll_checkbox.setChecked(True)
        self.scroll_checkbox.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        antidetect_layout.addWidget(self.scroll_checkbox)
        
        scroll_layout.addWidget(antidetect_group)
        
        # Info label
        info_label = QLabel(
            "ℹ️ <b>Tip:</b> Enable all anti-detection settings for human-like behavior.<br>"
            "Use 'Search & Visit' for organic Google traffic or 'Visit Custom URL' for direct visits."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #f5f5f5; border-radius: 5px;")
        scroll_layout.addWidget(info_label)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_adsense_tab(self) -> QWidget:
        """Tab 7: AdSense Website Traffic (No Ad Clicks)"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("💰 AdSense Website Traffic")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: WEBSITE MANAGEMENT ===
        website_group = QGroupBox("🌐 Website Management")
        website_group.setFont(QFont("Arial", 11, QFont.Bold))
        website_layout = QVBoxLayout(website_group)
        website_layout.setSpacing(10)
        
        # Add website input
        add_url_layout = QHBoxLayout()
        add_url_layout.addWidget(QLabel("Add Website URL:"))
        self.adsense_add_url_input = QLineEdit()
        self.adsense_add_url_input.setPlaceholderText("https://example.com")
        self.adsense_add_url_input.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        add_url_layout.addWidget(self.adsense_add_url_input)
        
        add_btn = QPushButton("➕ Add")
        add_btn.setFixedWidth(80)
        add_btn.setFont(QFont("Arial", 10, QFont.Bold))
        add_btn.clicked.connect(self.adsense_add_website)
        add_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        add_url_layout.addWidget(add_btn)
        website_layout.addLayout(add_url_layout)
        
        # Website list display
        website_list_label = QLabel("📋 Added Websites:")
        website_list_label.setStyleSheet("font-size: 11px; color: #333; font-weight: bold;")
        website_layout.addWidget(website_list_label)
        
        self.adsense_website_list = QTextEdit()
        self.adsense_website_list.setReadOnly(True)
        self.adsense_website_list.setMaximumHeight(150)
        self.adsense_website_list.setPlaceholderText("Added websites will appear here...")
        self.adsense_website_list.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #4CAF50;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        website_layout.addWidget(self.adsense_website_list)
        
        # Remove and Refresh buttons
        btn_layout = QHBoxLayout()
        
        remove_btn = QPushButton("🗑️ Remove Selected")
        remove_btn.setFixedHeight(40)
        remove_btn.setFont(QFont("Arial", 10, QFont.Bold))
        remove_btn.clicked.connect(self.adsense_remove_website)
        remove_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        btn_layout.addWidget(remove_btn)
        
        refresh_btn = QPushButton("🔄 Refresh List")
        refresh_btn.setFixedHeight(40)
        refresh_btn.setFont(QFont("Arial", 10, QFont.Bold))
        refresh_btn.clicked.connect(self.adsense_refresh_list)
        refresh_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        btn_layout.addWidget(refresh_btn)
        
        website_layout.addLayout(btn_layout)
        scroll_layout.addWidget(website_group)
        
        # === SECTION 2: TRAFFIC GENERATION ===
        traffic_group = QGroupBox("🎯 Traffic Generation")
        traffic_group.setFont(QFont("Arial", 11, QFont.Bold))
        traffic_layout = QVBoxLayout(traffic_group)
        traffic_layout.setSpacing(10)
        
        # Visit duration
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("⏱️ Visit duration (sec):"))
        self.adsense_duration = QSpinBox()
        self.adsense_duration.setRange(10, 300)
        self.adsense_duration.setValue(30)
        self.adsense_duration.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        duration_layout.addWidget(self.adsense_duration)
        traffic_layout.addLayout(duration_layout)
        
        # Random selection checkbox
        self.adsense_random_check = QCheckBox("🔀 Random Website Selection (Each phone gets different website)")
        self.adsense_random_check.setChecked(True)
        self.adsense_random_check.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        traffic_layout.addWidget(self.adsense_random_check)
        
        # Anti-detection info
        antidetect_info = QLabel(
            "🛡️ <b>Anti-Detection Enabled:</b><br>"
            "• Random delays between actions (5-25s)<br>"
            "• Human-like scrolling patterns<br>"
            "• Random coordinates (±15px)<br>"
            "• Unique visit duration per device"
        )
        antidetect_info.setWordWrap(True)
        antidetect_info.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #f5f5f5; border-radius: 5px;")
        traffic_layout.addWidget(antidetect_info)
        
        # Send traffic button
        send_traffic_btn = QPushButton("🚀 Send Traffic to Websites")
        send_traffic_btn.setFixedHeight(55)
        send_traffic_btn.setFont(QFont("Arial", 13, QFont.Bold))
        send_traffic_btn.clicked.connect(self.adsense_send_traffic)
        send_traffic_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9C27B0, stop:1 #7B1FA2);
                color: white;
                border-radius: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background: #7B1FA2; }
        """)
        traffic_layout.addWidget(send_traffic_btn)
        
        # Visited websites tracker
        visited_label = QLabel("📊 Visited Websites Tracker:")
        visited_label.setStyleSheet("font-size: 11px; color: #333; font-weight: bold;")
        traffic_layout.addWidget(visited_label)
        
        self.adsense_visited_display = QTextEdit()
        self.adsense_visited_display.setReadOnly(True)
        self.adsense_visited_display.setMaximumHeight(120)
        self.adsense_visited_display.setPlaceholderText("Visited websites will appear here with device info...")
        self.adsense_visited_display.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #9C27B0;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        traffic_layout.addWidget(self.adsense_visited_display)
        
        scroll_layout.addWidget(traffic_group)
        
        # Info label
        info_label = QLabel(
            "ℹ️ <b>Note:</b> This tool sends ORGANIC traffic only. No ad clicks are performed.<br>"
            "Manual ad interaction required for AdSense compliance."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #FFF9C4; border-radius: 5px; border: 1px solid #FFC107;")
        scroll_layout.addWidget(info_label)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_yt_scheduler_tab(self) -> QWidget:
        """Tab 8: YouTube Scheduler - Professional with all controls"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("⏰ YouTube Scheduler")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: SCHEDULE SETTINGS ===
        schedule_group = QGroupBox("⏰ Schedule Settings")
        schedule_group.setFont(QFont("Arial", 11, QFont.Bold))
        schedule_layout = QGridLayout(schedule_group)
        schedule_layout.setSpacing(10)
        
        # Start Time
        schedule_layout.addWidget(QLabel("🕐 Start Time:"), 0, 0)
        self.yt_start_time = QLineEdit("09:00")
        self.yt_start_time.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        schedule_layout.addWidget(self.yt_start_time, 0, 1)
        
        # End Time
        schedule_layout.addWidget(QLabel("🕐 End Time:"), 1, 0)
        self.yt_end_time = QLineEdit("18:00")
        self.yt_end_time.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        schedule_layout.addWidget(self.yt_end_time, 1, 1)
        
        # Interval
        schedule_layout.addWidget(QLabel("🔁 Interval (minutes):"), 2, 0)
        self.yt_interval = QSpinBox()
        self.yt_interval.setRange(5, 240)
        self.yt_interval.setValue(30)
        self.yt_interval.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        schedule_layout.addWidget(self.yt_interval, 2, 1)
        
        # Days selection
        days_label = QLabel("📅 Active Days:")
        schedule_layout.addWidget(days_label, 3, 0)
        
        days_layout = QHBoxLayout()
        self.yt_day_checks = {}
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        for day in days:
            cb = QCheckBox(day)
            cb.setChecked(True)  # All days selected by default
            cb.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
            days_layout.addWidget(cb)
            self.yt_day_checks[day] = cb
        
        schedule_layout.addLayout(days_layout, 3, 1)
        
        scroll_layout.addWidget(schedule_group)
        
        # === SECTION 2: ACTION SELECTION ===
        action_group = QGroupBox("🎬 Action Selection")
        action_group.setFont(QFont("Arial", 11, QFont.Bold))
        action_layout = QVBoxLayout(action_group)
        action_layout.setSpacing(10)
        
        # Action dropdown
        action_layout.addWidget(QLabel("Select Action:"))
        self.yt_action_combo = QComboBox()
        self.yt_action_combo.addItems([
            "🎬 Watch Video",
            "👍 Like Video",
            "👤 Subscribe to Channel",
            "💬 Comment on Video",
            "🔍 Search Keyword"
        ])
        self.yt_action_combo.setStyleSheet("""
            QComboBox {
                padding: 10px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        action_layout.addWidget(self.yt_action_combo)
        
        scroll_layout.addWidget(action_group)
        
        # === SECTION 3: CONFIGURATION ===
        config_group = QGroupBox("⚙️ Action Configuration")
        config_group.setFont(QFont("Arial", 11, QFont.Bold))
        config_layout = QVBoxLayout(config_group)
        config_layout.setSpacing(10)
        
        # Target keyword/channel
        config_layout.addWidget(QLabel("🎯 Target Keyword / Channel:"))
        self.yt_target_input = QLineEdit()
        self.yt_target_input.setPlaceholderText("Enter keyword or channel name...")
        self.yt_target_input.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        config_layout.addWidget(self.yt_target_input)
        
        # Video URL (optional)
        config_layout.addWidget(QLabel("📹 Specific Video URL (Optional):"))
        self.yt_video_url = QLineEdit()
        self.yt_video_url.setPlaceholderText("https://youtube.com/watch?v=...")
        self.yt_video_url.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        config_layout.addWidget(self.yt_video_url)
        
        # Comment text
        config_layout.addWidget(QLabel("💬 Comment Text (If comment action):"))
        self.yt_comment_text = QTextEdit()
        self.yt_comment_text.setPlaceholderText("Great video! Thanks for sharing...\nVery informative content!")
        self.yt_comment_text.setMaximumHeight(80)
        self.yt_comment_text.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #2196F3;
                border-radius: 5px;
                font-size: 12px;
            }
        """)
        config_layout.addWidget(self.yt_comment_text)
        
        # Watch duration
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("⏱️ Watch Duration (sec):"))
        self.yt_watch_duration = QSpinBox()
        self.yt_watch_duration.setRange(10, 600)
        self.yt_watch_duration.setValue(60)
        self.yt_watch_duration.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        duration_layout.addWidget(self.yt_watch_duration)
        config_layout.addLayout(duration_layout)
        
        scroll_layout.addWidget(config_group)
        
        # === SECTION 4: CONTROLS ===
        controls_group = QGroupBox("🎮 Scheduler Controls")
        controls_group.setFont(QFont("Arial", 11, QFont.Bold))
        controls_layout = QVBoxLayout(controls_group)
        controls_layout.setSpacing(10)
        
        # Enable checkbox
        self.yt_scheduler_enable = QCheckBox("✅ Enable YouTube Scheduler")
        self.yt_scheduler_enable.setChecked(False)
        self.yt_scheduler_enable.setStyleSheet("QCheckBox { font-size: 12px; padding: 8px; font-weight: bold; }")
        controls_layout.addWidget(self.yt_scheduler_enable)
        
        # Control buttons
        btn_layout = QGridLayout()
        btn_layout.setSpacing(10)
        
        # Start button
        start_btn = QPushButton("▶️ Start Scheduler")
        start_btn.setFixedHeight(50)
        start_btn.setFont(QFont("Arial", 11, QFont.Bold))
        start_btn.clicked.connect(self.start_yt_scheduler)
        start_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        btn_layout.addWidget(start_btn, 0, 0)
        
        # Stop button
        stop_btn = QPushButton("⏹️ Stop Scheduler")
        stop_btn.setFixedHeight(50)
        stop_btn.setFont(QFont("Arial", 11, QFont.Bold))
        stop_btn.clicked.connect(self.stop_yt_scheduler)
        stop_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        btn_layout.addWidget(stop_btn, 0, 1)
        
        # Pause button
        pause_btn = QPushButton("⏸️ Pause Scheduler")
        pause_btn.setFixedHeight(50)
        pause_btn.setFont(QFont("Arial", 11, QFont.Bold))
        pause_btn.clicked.connect(self.pause_yt_scheduler)
        pause_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        btn_layout.addWidget(pause_btn, 1, 0)
        
        # Reset button
        reset_btn = QPushButton("🔄 Reset Scheduler")
        reset_btn.setFixedHeight(50)
        reset_btn.setFont(QFont("Arial", 11, QFont.Bold))
        reset_btn.clicked.connect(self.reset_yt_scheduler)
        reset_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
        """)
        btn_layout.addWidget(reset_btn, 1, 1)
        
        controls_layout.addLayout(btn_layout)
        scroll_layout.addWidget(controls_group)
        
        # === SECTION 5: STATUS & LOG ===
        status_group = QGroupBox("📊 Scheduler Status & Log")
        status_group.setFont(QFont("Arial", 11, QFont.Bold))
        status_layout = QVBoxLayout(status_group)
        status_layout.setSpacing(10)
        
        # Status display
        self.yt_scheduler_status = QLabel(
            "Status: ⏸️ Idle\n"
            "Next Run: Not scheduled\n"
            "Total Runs Today: 0\n"
            "Last Run: Never"
        )
        self.yt_scheduler_status.setStyleSheet("""
            QLabel {
                padding: 10px;
                background: #f5f5f5;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        status_layout.addWidget(self.yt_scheduler_status)
        
        # Execution log
        log_label = QLabel("📋 Recent Execution Log:")
        log_label.setStyleSheet("font-size: 11px; color: #333; font-weight: bold;")
        status_layout.addWidget(log_label)
        
        self.yt_scheduler_log = QTextEdit()
        self.yt_scheduler_log.setReadOnly(True)
        self.yt_scheduler_log.setMaximumHeight(150)
        self.yt_scheduler_log.setPlaceholderText("Scheduler execution log will appear here...")
        self.yt_scheduler_log.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #4CAF50;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        status_layout.addWidget(self.yt_scheduler_log)
        
        scroll_layout.addWidget(status_group)
        
        # Info label
        info_label = QLabel(
            "ℹ️ <b>How it works:</b><br>"
            "• Set start/end time and interval<br>"
            "• Select action and configure it<br>"
            "• Enable scheduler and click Start<br>"
            "• Scheduler will run actions at specified intervals within time range"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #f5f5f5; border-radius: 5px;")
        scroll_layout.addWidget(info_label)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_adsense_scheduler_tab(self) -> QWidget:
        """Tab 9: AdSense Scheduler - Professional with all controls"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("💰⏰ AdSense Scheduler")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)
        
        # Scrollable area
        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)
        
        # === SECTION 1: SCHEDULE SETTINGS ===
        schedule_group = QGroupBox("⏰ Schedule Settings")
        schedule_group.setFont(QFont("Arial", 11, QFont.Bold))
        schedule_layout = QGridLayout(schedule_group)
        schedule_layout.setSpacing(10)
        
        # Start Time
        schedule_layout.addWidget(QLabel("🕐 Start Time:"), 0, 0)
        self.adsense_start_time = QLineEdit("10:00")
        self.adsense_start_time.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        schedule_layout.addWidget(self.adsense_start_time, 0, 1)
        
        # End Time
        schedule_layout.addWidget(QLabel("🕐 End Time:"), 1, 0)
        self.adsense_end_time = QLineEdit("20:00")
        self.adsense_end_time.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        schedule_layout.addWidget(self.adsense_end_time, 1, 1)
        
        # Interval
        schedule_layout.addWidget(QLabel("🔁 Interval (minutes):"), 2, 0)
        self.adsense_interval = QSpinBox()
        self.adsense_interval.setRange(10, 300)
        self.adsense_interval.setValue(60)
        self.adsense_interval.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        schedule_layout.addWidget(self.adsense_interval, 2, 1)
        
        # Session Duration
        schedule_layout.addWidget(QLabel("⏱️ Session Duration (minutes):"), 3, 0)
        self.adsense_session_duration = QSpinBox()
        self.adsense_session_duration.setRange(1, 30)
        self.adsense_session_duration.setValue(5)
        self.adsense_session_duration.setStyleSheet("QSpinBox { padding: 8px; font-size: 12px; }")
        schedule_layout.addWidget(self.adsense_session_duration, 3, 1)
        
        # Days selection
        days_label = QLabel("📅 Active Days:")
        schedule_layout.addWidget(days_label, 4, 0)
        
        days_layout = QHBoxLayout()
        self.adsense_day_checks = {}
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        for day in days:
            cb = QCheckBox(day)
            cb.setChecked(True)
            cb.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
            days_layout.addWidget(cb)
            self.adsense_day_checks[day] = cb
        
        schedule_layout.addLayout(days_layout, 4, 1)
        
        scroll_layout.addWidget(schedule_group)
        
        # === SECTION 2: WEBSITE SELECTION ===
        website_group = QGroupBox("🌐 Website Selection")
        website_group.setFont(QFont("Arial", 11, QFont.Bold))
        website_layout = QVBoxLayout(website_group)
        website_layout.setSpacing(10)
        
        # Info
        website_info = QLabel("ℹ️ Websites from AdSense Tab will be used automatically")
        website_info.setWordWrap(True)
        website_info.setStyleSheet("color: #666; font-size: 11px; padding: 8px; background: #f5f5f5; border-radius: 5px;")
        website_layout.addWidget(website_info)
        
        # Random selection checkbox
        self.adsense_random_website = QCheckBox("🔀 Random Website Selection (Each session uses different website)")
        self.adsense_random_website.setChecked(True)
        self.adsense_random_website.setStyleSheet("QCheckBox { font-size: 11px; padding: 5px; }")
        website_layout.addWidget(self.adsense_random_website)
        
        scroll_layout.addWidget(website_group)
        
        # === SECTION 3: BROWSER SETTINGS ===
        browser_group = QGroupBox("🌐 Browser Settings")
        browser_group.setFont(QFont("Arial", 11, QFont.Bold))
        browser_layout = QVBoxLayout(browser_group)
        browser_layout.setSpacing(10)
        
        # Browser selection
        browser_layout.addWidget(QLabel("Select Browser:"))
        self.adsense_browser_combo = QComboBox()
        self.adsense_browser_combo.addItems([
            "🌐 Chrome (Default)",
            "🦊 Firefox",
            "🦁 Brave",
            "🥝 Kiwi Browser",
            "📱 Via Browser",
            "🔵 Bing"
        ])
        self.adsense_browser_combo.setStyleSheet("""
            QComboBox {
                padding: 10px;
                font-size: 12px;
                border: 2px solid #2196F3;
                border-radius: 5px;
            }
        """)
        browser_layout.addWidget(self.adsense_browser_combo)
        
        # Anti-detection info
        antidetect_info = QLabel(
            "🛡️ <b>Anti-Detection Enabled:</b><br>"
            "• Random delays between actions (5-25s)<br>"
            "• Human-like scrolling patterns<br>"
            "• Random coordinates (±15px)<br>"
            "• Unique session duration per device"
        )
        antidetect_info.setWordWrap(True)
        antidetect_info.setStyleSheet("color: #666; font-size: 11px; padding: 10px; background: #f5f5f5; border-radius: 5px;")
        browser_layout.addWidget(antidetect_info)
        
        scroll_layout.addWidget(browser_group)
        
        # === SECTION 4: CONTROLS ===
        controls_group = QGroupBox("🎮 Scheduler Controls")
        controls_group.setFont(QFont("Arial", 11, QFont.Bold))
        controls_layout = QVBoxLayout(controls_group)
        controls_layout.setSpacing(10)
        
        # Enable checkbox
        self.adsense_scheduler_enable = QCheckBox("✅ Enable AdSense Scheduler")
        self.adsense_scheduler_enable.setChecked(False)
        self.adsense_scheduler_enable.setStyleSheet("QCheckBox { font-size: 12px; padding: 8px; font-weight: bold; }")
        controls_layout.addWidget(self.adsense_scheduler_enable)
        
        # Control buttons
        btn_layout = QGridLayout()
        btn_layout.setSpacing(10)
        
        # Start button
        start_btn = QPushButton("▶️ Start Scheduler")
        start_btn.setFixedHeight(50)
        start_btn.setFont(QFont("Arial", 11, QFont.Bold))
        start_btn.clicked.connect(self.start_adsense_scheduler)
        start_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
        """)
        btn_layout.addWidget(start_btn, 0, 0)
        
        # Stop button
        stop_btn = QPushButton("⏹️ Stop Scheduler")
        stop_btn.setFixedHeight(50)
        stop_btn.setFont(QFont("Arial", 11, QFont.Bold))
        stop_btn.clicked.connect(self.stop_adsense_scheduler)
        stop_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f44336, stop:1 #d32f2f);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #d32f2f; }
        """)
        btn_layout.addWidget(stop_btn, 0, 1)
        
        # Pause button
        pause_btn = QPushButton("⏸️ Pause Scheduler")
        pause_btn.setFixedHeight(50)
        pause_btn.setFont(QFont("Arial", 11, QFont.Bold))
        pause_btn.clicked.connect(self.pause_adsense_scheduler)
        pause_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FF9800, stop:1 #F57C00);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        btn_layout.addWidget(pause_btn, 1, 0)
        
        # Reset button
        reset_btn = QPushButton("🔄 Reset Scheduler")
        reset_btn.setFixedHeight(50)
        reset_btn.setFont(QFont("Arial", 11, QFont.Bold))
        reset_btn.clicked.connect(self.reset_adsense_scheduler)
        reset_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #607D8B, stop:1 #546E7A);
                color: white;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background: #546E7A; }
        """)
        btn_layout.addWidget(reset_btn, 1, 1)
        
        controls_layout.addLayout(btn_layout)
        scroll_layout.addWidget(controls_group)
        
        # === SECTION 5: STATUS & LOG ===
        status_group = QGroupBox("📊 Scheduler Status & Log")
        status_group.setFont(QFont("Arial", 11, QFont.Bold))
        status_layout = QVBoxLayout(status_group)
        status_layout.setSpacing(10)
        
        # Status display
        self.adsense_scheduler_status = QLabel(
            "Status: ⏸️ Idle\n"
            "Next Run: Not scheduled\n"
            "Total Sessions Today: 0\n"
            "Last Run: Never"
        )
        self.adsense_scheduler_status.setStyleSheet("""
            QLabel {
                padding: 10px;
                background: #f5f5f5;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        status_layout.addWidget(self.adsense_scheduler_status)
        
        # Execution log
        log_label = QLabel("📋 Recent Execution Log:")
        log_label.setStyleSheet("font-size: 11px; color: #333; font-weight: bold;")
        status_layout.addWidget(log_label)
        
        self.adsense_scheduler_log = QTextEdit()
        self.adsense_scheduler_log.setReadOnly(True)
        self.adsense_scheduler_log.setMaximumHeight(150)
        self.adsense_scheduler_log.setPlaceholderText("Scheduler execution log will appear here...")
        self.adsense_scheduler_log.setStyleSheet("""
            QTextEdit {
                padding: 8px;
                border: 2px solid #9C27B0;
                border-radius: 5px;
                font-size: 11px;
                font-family: monospace;
            }
        """)
        status_layout.addWidget(self.adsense_scheduler_log)
        
        scroll_layout.addWidget(status_group)
        
        # Compliance warning
        warning_label = QLabel(
            "⚠️ <b>AdSense Compliance:</b><br>"
            "• No automated ad clicks performed<br>"
            "• Only organic website traffic generated<br>"
            "• Manual ad interaction required<br>"
            "• Follow AdSense Terms of Service"
        )
        warning_label.setWordWrap(True)
        warning_label.setStyleSheet("color: #d32f2f; font-size: 11px; padding: 10px; background: #FFEBEE; border-radius: 5px; border: 1px solid #f44336;")
        scroll_layout.addWidget(warning_label)
        
        scroll_layout.addStretch()
        
        # Add scroll to main layout
        from PyQt5.QtWidgets import QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)
        
        return tab
    
    def create_superproxy_tab(self) -> QWidget:
        """Tab: Super Proxy (com.scheler.superproxy) — open app, start VPN via UI tap, stop via force-stop."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)

        title = QLabel("🛡️ Super Proxy")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #1a237e; padding: 8px;")
        layout.addWidget(title)

        scroll = QWidget()
        scroll_layout = QVBoxLayout(scroll)
        scroll_layout.setSpacing(12)

        pkg_group = QGroupBox("📦 Package")
        pkg_group.setFont(QFont("Arial", 11, QFont.Bold))
        pkg_layout = QHBoxLayout(pkg_group)
        pkg_layout.addWidget(QLabel("Package name:"))
        self.superproxy_package_input = QLineEdit("com.scheler.superproxy")
        self.superproxy_package_input.setPlaceholderText("com.scheler.superproxy")
        self.superproxy_package_input.setStyleSheet(
            "QLineEdit { padding: 8px; font-size: 12px; border: 2px solid #607D8B; border-radius: 5px; }"
        )
        pkg_layout.addWidget(self.superproxy_package_input, 1)
        scroll_layout.addWidget(pkg_group)

        actions_group = QGroupBox("▶️ Actions (selected devices)")
        actions_group.setFont(QFont("Arial", 11, QFont.Bold))
        actions_layout = QVBoxLayout(actions_group)
        actions_layout.setSpacing(10)

        open_btn = QPushButton("📲 Open Super Proxy app")
        open_btn.setFixedHeight(48)
        open_btn.setFont(QFont("Arial", 10, QFont.Bold))
        open_btn.setStyleSheet(
            "QPushButton { background: #455A64; color: white; border-radius: 8px; font-weight: bold; }"
            "QPushButton:hover { background: #37474F; }"
        )
        open_btn.clicked.connect(self.superproxy_open_app)
        actions_layout.addWidget(open_btn)

        start_btn = QPushButton("▶️ Start proxy (VPN on)")
        start_btn.setFixedHeight(48)
        start_btn.setFont(QFont("Arial", 10, QFont.Bold))
        start_btn.setStyleSheet(
            "QPushButton { background: #2E7D32; color: white; border-radius: 8px; font-weight: bold; }"
            "QPushButton:hover { background: #1B5E20; }"
        )
        start_btn.clicked.connect(self.superproxy_start_proxy)
        actions_layout.addWidget(start_btn)

        stop_btn = QPushButton("⏹️ Stop proxy (force-stop app)")
        stop_btn.setFixedHeight(48)
        stop_btn.setFont(QFont("Arial", 10, QFont.Bold))
        stop_btn.setStyleSheet(
            "QPushButton { background: #C62828; color: white; border-radius: 8px; font-weight: bold; }"
            "QPushButton:hover { background: #B71C1C; }"
        )
        stop_btn.clicked.connect(self.superproxy_stop_proxy)
        actions_layout.addWidget(stop_btn)

        scroll_layout.addWidget(actions_group)

        info = QLabel(
            "<b>Open</b> launches the app (ADB monkey).<br>"
            "<b>Start</b> opens the app then tries to tap a control named like "
            "<i>Start</i>, <i>Connect</i>, <i>Turn on</i> via UIAutomator2 — screen on honi chahiye; "
            "English UI pe best kaam karega.<br>"
            "<b>Stop</b> runs <code>adb shell am force-stop &lt;package&gt;</code> (VPN band, app kill)."
        )
        info.setWordWrap(True)
        info.setStyleSheet(
            "color: #444; font-size: 11px; padding: 10px; background: #ECEFF1; border-radius: 6px;"
        )
        scroll_layout.addWidget(info)
        scroll_layout.addStretch()

        scroll_area = QScrollArea()
        scroll_area.setWidget(scroll)
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)

        return tab

    def create_activity_log(self) -> QWidget:
        """Activity log at bottom"""
        log_group = QGroupBox("📋 Activity Log")
        log_group.setFont(QFont("Arial", 10, QFont.Bold))
        layout = QVBoxLayout(log_group)
        
        self.activity_log = QTextEdit()
        self.activity_log.setReadOnly(True)
        self.activity_log.setMaximumHeight(150)
        self.activity_log.setStyleSheet("""
            QTextEdit {
                background: #263238;
                color: #4CAF50;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
                padding: 8px;
            }
        """)
        layout.addWidget(self.activity_log)
        
        # Clear button
        clear_btn = QPushButton("🗑️ Clear Log")
        clear_btn.clicked.connect(lambda: self.activity_log.clear())
        clear_btn.setStyleSheet("QPushButton { background: #f44336; color: white; padding: 6px; border-radius: 4px; font-weight: bold; }")
        layout.addWidget(clear_btn)
        
        return log_group
    
    # ==================== EVENT HANDLERS ====================
    
    def scan_devices(self):
        """Scan for connected devices"""
        self.add_log("🔍 Scanning for devices...", "info")
        self.ui_device_worker.scan_devices()
    
    def on_devices_found(self, devices: list):
        """Update device table with found devices"""
        self.device_table.setRowCount(0)
        self.connected_devices = devices
        online_count = sum(1 for d in devices if d.get("online"))
        wifi_serials = []
        wifi_endpoints_dirty = False
        
        for i, device in enumerate(devices):
            self.device_table.insertRow(i)
            serial = device.get("serial", "Unknown")
            if self._is_wifi_serial(serial):
                wifi_serials.append(serial)
                if serial not in self._wifi_known_endpoints:
                    self._wifi_known_endpoints.add(serial)
                    wifi_endpoints_dirty = True
            
            # Setup phone worker for this device
            self.setup_phone_worker_signals(serial)
            if (not self._safe_stability_mode) and device.get("online") and serial not in self._usb_stabilized_serials:
                self._usb_stabilized_serials.add(serial)
                threading.Thread(target=self._stabilize_usb_device, args=(serial,), daemon=True).start()
            
            # Column 0: Checkbox
            checkbox = QTableWidgetItem()
            checkbox.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            checkbox.setCheckState(Qt.Checked)  # Default checked
            checkbox.setText("")  # No text, just checkbox
            self.device_table.setItem(i, 0, checkbox)
            
            # Column 1: Model
            self.device_table.setItem(i, 1, QTableWidgetItem(device.get("model", "Unknown")))
            
            # Column 2: Serial
            self.device_table.setItem(i, 2, QTableWidgetItem(serial))
            
            # Column 3: Battery (safe mode: use scan-time value, no UI thread races)
            batt = device.get("battery")
            if isinstance(batt, int) and batt >= 0:
                icon = "🔋"
                battery_text = f"{icon} {batt}%"
            else:
                battery_text = "🔋 --"
            battery_item = QTableWidgetItem(battery_text)
            if isinstance(batt, int):
                if batt > 50:
                    battery_item.setForeground(Qt.green)
                elif batt > 20:
                    battery_item.setForeground(Qt.darkYellow)
                else:
                    battery_item.setForeground(Qt.red)
            self.device_table.setItem(i, 3, battery_item)
            
            # Column 4-7: Action buttons (Like, Dis, Sub, Cmt)
            for col, action in enumerate(["Like", "Dis", "Sub", "Cmt"], 4):
                btn = QPushButton(action)
                btn.setFixedHeight(30)
                btn.setFont(QFont("Arial", 9, QFont.Bold))
                btn.setStyleSheet("QPushButton { background: #2196F3; color: white; border-radius: 3px; }")
                btn.clicked.connect(lambda checked, s=serial, a=action: self.execute_action(s, a))
                self.device_table.setCellWidget(i, col, btn)
            
            # Column 8: Status
            self.device_table.setItem(i, 8, QTableWidgetItem("✅ Ready"))
            
            # Column 9: Progress
            self.device_table.setItem(i, 9, QTableWidgetItem("0%"))
            
            # Optional background refresh only when safe mode is disabled.
            if not self._safe_stability_mode:
                import threading
                threading.Thread(target=self.update_battery_info, args=(serial, i), daemon=True).start()
        
        # Update device count
        self.devices_count_label.setText(f"Devices: {len(devices)}")
        
        # Update selected count
        self.selected_count_label.setText(f"Selected: {len(devices)}")
        self._refresh_wifi_devices_list(wifi_serials)
        if wifi_endpoints_dirty:
            self._save_wifi_known_endpoints()

        if online_count > 0:
            self._empty_scan_streak = 0
            self.adb_status_label.setText("🟢 ADB: Connected")
            self.adb_status_label.setStyleSheet("color: #4CAF50;")
            self.add_log(f"✅ Found {len(devices)} devices ({online_count} online)", "success")
        else:
            self._empty_scan_streak += 1
            self.adb_status_label.setText("🟠 ADB: No online device")
            self.adb_status_label.setStyleSheet("color: #FF9800;")
            self.add_log(f"⚠️ Found {len(devices)} devices, but 0 online", "error")
            # Auto-recovery temporarily disabled due stability issue; keep manual controls.

    def _is_wifi_serial(self, serial: str) -> bool:
        return bool(re.match(r"^\d+\.\d+\.\d+\.\d+:\d+$", (serial or "").strip()))

    def _refresh_wifi_devices_list(self, wifi_serials: list[str]):
        if not hasattr(self, "wifi_devices_list"):
            return
        if wifi_serials:
            txt = "\n".join(sorted(set(wifi_serials)))
        elif self._wifi_known_endpoints:
            txt = "Known endpoints (offline now):\n" + "\n".join(sorted(self._wifi_known_endpoints))
        else:
            txt = "No WiFi ADB devices yet."
        self.wifi_devices_list.setPlainText(txt)

    def _save_wifi_known_endpoints(self):
        try:
            data = {
                "endpoints": sorted(self._wifi_known_endpoints),
                "usb_serial_to_endpoint": dict(self._wifi_usb_serial_to_endpoint),
            }
            with open(self._wifi_store_file, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _load_wifi_known_endpoints(self):
        try:
            if not os.path.isfile(self._wifi_store_file):
                return
            with open(self._wifi_store_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                for ep in data:
                    if self._is_wifi_serial(str(ep)):
                        self._wifi_known_endpoints.add(str(ep))
                return
            eps = data.get("endpoints") or []
            for ep in eps:
                if self._is_wifi_serial(str(ep)):
                    self._wifi_known_endpoints.add(str(ep))
            usb_map = data.get("usb_serial_to_endpoint") or {}
            if isinstance(usb_map, dict):
                for ser, ep in usb_map.items():
                    ep_s = str(ep).strip()
                    if self._is_wifi_serial(ep_s):
                        self._wifi_usb_serial_to_endpoint[str(ser)] = ep_s
                        self._wifi_known_endpoints.add(ep_s)
        except Exception:
            pass

    def pair_wifi_debugging(self):
        host_port = (self.wifi_pair_host_input.text().strip() if hasattr(self, "wifi_pair_host_input") else "")
        code = (self.wifi_pair_code_input.text().strip() if hasattr(self, "wifi_pair_code_input") else "")
        if not host_port or not code:
            self.add_log("❌ Pair requires host:port and 6-digit code", "error")
            return
        ok, msg = adb.pair_endpoint(host_port, code)
        if ok:
            self.add_log(f"🔐 Pair success: {msg}", "success")
        else:
            self.add_log(f"❌ Pair failed: {msg}", "error")

    def connect_wifi_endpoint_manual(self):
        endpoint = (self.wifi_connect_host_input.text().strip() if hasattr(self, "wifi_connect_host_input") else "")
        if not endpoint:
            self.add_log("❌ Enter connect endpoint ip:port", "error")
            return
        ok, msg = adb.connect_endpoint(endpoint)
        if ok:
            self._wifi_known_endpoints.add(endpoint)
            self._wifi_reconnect_pause_until = 0.0
            self._save_wifi_known_endpoints()
            self.add_log(f"✅ Connected {endpoint}: {msg}", "success")
            self.scan_devices()
        else:
            self.add_log(f"❌ Connect failed {endpoint}: {msg}", "error")

    def _stabilize_usb_device(self, serial: str):
        """Best-effort USB stability tweaks to reduce sleep/disconnect."""
        try:
            adb.run_adb(serial, "shell", "settings", "put", "global", "stay_on_while_plugged_in", "3")
            adb.run_adb(serial, "shell", "svc", "power", "stayon", "usb")
            self._log_threadsafe(f"🔌 USB stabilize applied on {serial}", "info")
        except Exception:
            # Not all devices support these commands; ignore safely.
            pass

    def _trigger_adb_recovery(self):
        """Auto-recover when USB devices suddenly disappear from ADB."""
        self._adb_recover_busy = True
        self.add_log("🛠️ Auto-recover: restarting ADB server...", "info")
        # Keep this on UI thread to avoid unsafe cross-thread Qt callbacks.
        ok, msg = adb.restart_adb_server()
        time.sleep(1.0)
        scanned = adb.list_devices()
        self._adb_recover_busy = False
        if ok:
            self.add_log(f"✅ ADB server restarted: {(msg or 'ok')[:120]}", "success")
        else:
            self.add_log(f"❌ ADB restart failed: {msg}", "error")
        self.on_devices_found(scanned)
    
    def on_device_selected(self, row, col):
        """Handle device selection"""
        if row < len(self.connected_devices):
            self.selected_device_serial = self.connected_devices[row].get("serial")
            self.add_log(f"Selected device: {self.selected_device_serial}", "info")
    
    def on_progress_update(self, serial: str, progress: int):
        """Update device progress"""
        # Find device row and update progress
        for row in range(self.device_table.rowCount()):
            serial_item = self.device_table.item(row, 2)
            if serial_item and serial_item.text() == serial:
                self.device_table.setItem(row, 9, QTableWidgetItem(f"{progress}%"))
                break
    
    def on_action_complete(self, serial: str, result: str):
        """Handle action completion"""
        self.add_log(f"✅ {serial}: {result}", "success")
    
    def on_sidebar_changed(self, index: int):
        """Switch tab when sidebar selection changes"""
        self.stacked_widget.setCurrentIndex(index)
        tab_names = [
            "Navigation", "System", "YouTube", "Warmup", "Apps",
            "Browser", "AdSense", "YT Scheduler", "AdSense Sch", "SuperProxy",
        ]
        if index < len(tab_names):
            self.add_log(f"Switched to {tab_names[index]} tab", "info")
    
    def toggle_broadcast(self):
        """Toggle broadcast mode"""
        self.broadcast_mode = self.broadcast_toggle.isChecked()
        if self.broadcast_mode:
            self.broadcast_toggle.setText("📢 Broadcast: ON")
            self.broadcast_label.setText("📢 Broadcast: ON")
            self.broadcast_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
            self.add_log("📢 Broadcast mode: ON", "success")
        else:
            self.broadcast_toggle.setText("📢 Broadcast: OFF")
            self.broadcast_label.setText("📢 Broadcast: OFF")
            self.broadcast_label.setStyleSheet("color: #f44336; font-weight: bold;")
            self.add_log("📢 Broadcast mode: OFF", "info")
    
    def add_log(self, message: str, msg_type: str = "info"):
        """Add message to activity log"""
        # Check if activity_log exists (might be called during initialization)
        if not hasattr(self, 'activity_log'):
            return
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if msg_type == "error":
            color = "#f44336"
        elif msg_type == "success":
            color = "#4CAF50"
        else:
            color = "#2196F3"
        
        self.activity_log.append(f'<span style="color:#888;">[{timestamp}]</span> <span style="color:{color};">{message}</span>')

    def _log_threadsafe(self, message: str, msg_type: str = "info"):
        """Thread-safe logging helper for worker/background threads."""
        self.ui_log_signal.emit(message, msg_type)
    
    def on_adb_command_completed(self, serial: str, command: str, success: bool, output: str):
        """Handle ADB command completion from worker thread"""
        if success:
            self.add_log(f"✅ {serial}: {output}", "success")
        else:
            self.add_log(f"❌ {serial}: {output}", "error")
    
    def setup_phone_worker_signals(self, serial: str):
        """Setup signals for a phone worker"""
        if serial in self._worker_signals_bound:
            return
        worker = self.phone_manager.get_worker(serial)
        worker.command_completed.connect(self.on_adb_command_completed)
        worker.worker_status.connect(lambda s, msg: self.add_log(f"📱 {s}: {msg}", "info"))
        self._worker_signals_bound.add(serial)
    
    # ==================== NAVIGATION ACTIONS ====================
    
    def phone_queue_u2(self, serials: list, action_name: str, log_label: str = ""):
        """Queue a named action for phone_worker / uiautomator2 (NOT raw shell)."""
        if not serials:
            self.add_log("❌ No devices selected", "error")
            return
        lbl = log_label or action_name
        self.add_log(f"▶ {lbl} → {len(serials)} device(s)", "info")
        for serial in serials:
            self.phone_manager.add_command(serial, action_name)
    
    def execute_keyevent(self, serials: list, keycode: int, log_name: str):
        """adb shell input keyevent <code> — no coordinates (see android_keyevents.py)."""
        if not serials:
            self.add_log("❌ No devices selected", "error")
            return
        self.add_log(f"⌨ {log_name} (keyevent {keycode})", "info")
        self.execute_adb_command(serials, ak.shell_input_keyevent(keycode), log_name)
    
    def nav_home(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_HOME, "HOME")
    
    def nav_back(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_BACK, "BACK")
    
    def nav_recent(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_APP_SWITCH, "APP_SWITCH / Recents")
    
    def nav_left(self):
        """Navigation tab: real swipe (DPAD often does nothing on phones)."""
        self.phone_queue_u2(self.target_serials_for_actions(), "Left", "Swipe left")
    
    def nav_right(self):
        self.phone_queue_u2(self.target_serials_for_actions(), "Right", "Swipe right")
    
    def nav_ok(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_DPAD_CENTER, "DPAD_CENTER / OK")
    
    def scroll_up(self):
        """Navigation tab: content scroll via U2 (not DPAD)."""
        self.phone_queue_u2(self.target_serials_for_actions(), "Scroll Up")
    
    def scroll_down(self):
        self.phone_queue_u2(self.target_serials_for_actions(), "Scroll Down")
    
    def close_all_recent(self):
        """Close all recent apps"""
        serials = self.target_serials_for_actions()
        self.add_log("❌ Closing all recent apps...", "info")
        
        def close_recent(serial):
            try:
                # Open recent apps
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_APP_SWITCH")
                import time
                time.sleep(1)
                
                # Swipe away all (swipe left multiple times)
                for _ in range(10):
                    adb.run_adb(serial, "shell", "input", "swipe", "800", "500", "200", "500")
                    time.sleep(0.3)
                
                # Press back to exit recent
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_BACK")
                return "All recent apps closed"
            except Exception as e:
                return f"Error: {str(e)}"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(close_recent, serials)
    
    def pin_app(self):
        """Pin current app in recent apps"""
        serials = self.target_serials_for_actions()
        self.add_log("📌 Pinning app...", "info")
        
        def pin_on_device(serial):
            try:
                # Open recent apps
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_APP_SWITCH")
                import time
                time.sleep(1)
                
                # Tap app icon (approximate center)
                adb.run_adb(serial, "shell", "input", "tap", "540", "300")
                time.sleep(0.5)
                
                # Tap pin icon (approximate)
                adb.run_adb(serial, "shell", "input", "tap", "540", "1000")
                return "App pinned"
            except Exception as e:
                return f"Error: {str(e)}"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(pin_on_device, serials)
    
    def unpin_app(self):
        """Unpin current app"""
        serials = self.target_serials_for_actions()
        self.add_log("📌❌ Unpinning app...", "info")
        
        def unpin_on_device(serial):
            try:
                # Touch and hold back + recent to unpin
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_BACK")
                import time
                time.sleep(0.5)
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_APP_SWITCH")
                time.sleep(1)
                return "App unpinned"
            except Exception as e:
                return f"Error: {str(e)}"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(unpin_on_device, serials)
    
    def open_notification(self):
        """Open shade — uiautomator2 `open_notification()` (KEYCODE 83 wrong on many phones)."""
        self.phone_queue_u2(self.target_serials_for_actions(), "Open Notification", "Open notification shade")
    
    def close_notification(self):
        """Collapse status bar / shade (system command, not random keycode)."""
        serials = self.target_serials_for_actions()
        # Works on stock Android; OEM may differ slightly
        self.execute_adb_command(serials, "cmd statusbar collapse", "Close notification shade")
    
    def lock_screen(self):
        """Safe + fast lock in parallel (no accidental wake)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Lock: no target devices", "error")
            return
        self.add_log(f"⚡ Fast lock on {len(serials)} device(s)...", "info")

        def lock_one(serial):
            try:
                u2_dev = get_u2_device(serial)
                ok = u2_dev.lock_screen_safe()
                return (ok, "Locked" if ok else "Lock failed")
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Lock", lock_one)
    
    def wake_screen(self):
        """Fast wake+unlock in parallel with verification retries."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Unlock: no target devices", "error")
            return
        self.add_log(f"⚡ Fast unlock on {len(serials)} device(s)...", "info")

        def unlock_one(serial):
            try:
                u2_dev = get_u2_device(serial)
                ok = u2_dev.wake_and_unlock()
                return (ok, "Wake & unlock done" if ok else "Unlock failed")
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Unlock", unlock_one)
    
    def vol_up(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_VOLUME_UP, "VOLUME_UP")
    
    def vol_down(self):
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_VOLUME_DOWN, "VOLUME_DOWN")
    
    def mute_toggle(self):
        """KEYCODE_VOLUME_MUTE — same as adb: input keyevent 164"""
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_VOLUME_MUTE, "VOLUME_MUTE")
    
    def toggle_screen_always_on(self):
        """Toggle screen always on"""
        is_on = self.screen_always_on_toggle.isChecked()
        serials = self.target_serials_for_actions()
        
        if is_on:
            self.screen_always_on_toggle.setText("☀️ Screen Always On: ON")
            self.add_log("☀️ Screen Always On: ENABLED", "success")
            
            # Try to disable screen timeout
            success_count = 0
            for serial in serials:
                try:
                    adb.set_stay_awake(serial, True)
                    success_count += 1
                except Exception:
                    pass
            
            if success_count > 0:
                self.add_log(f"✅ Screen Always On enabled for {success_count} devices (Android 11 and below)", "success")
                self.add_log("ℹ️ Android 12+: Please enable 'Stay awake' manually in Developer Options", "info")
        else:
            self.screen_always_on_toggle.setText("☀️ Screen Always On: OFF")
            self.add_log("☀️ Screen Always On: DISABLED", "info")
            
            # Reset screen timeout
            for serial in serials:
                try:
                    adb.set_stay_awake(serial, False)
                    adb.set_screen_timeout(serial, 30000)  # 30 seconds
                except Exception:
                    pass
            
            self.add_log("☀️ Screen timeout reset (Android 11 and below)", "success")
            self.add_log("ℹ️ Android 12+: Please set manually in Display settings", "info")
    
    def screenshot(self):
        serials = self.target_serials_for_actions()
        self.execute_adb_command(serials, "screencap -p /sdcard/screenshot.png", "Screenshot")

    def start_live_view(self):
        """Start scrcpy live mirror for first selected/target device."""
        serials = self.get_selected_serials() or self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Live View: no target devices", "error")
            return
        serial = serials[0]
        ok = self.screen_viewer.start_scrcpy(serial, window_title=f"MMB Live - {serial}")
        if ok:
            self.add_log(f"📺 Live View started: {serial}", "success")
        else:
            self.add_log(
                "❌ Live View start failed. Install scrcpy or set SCRCPY_PATH to scrcpy.exe",
                "error",
            )

    def stop_live_view(self):
        """Stop running scrcpy viewer."""
        try:
            self.screen_viewer.stop_scrcpy()
            self.add_log("🛑 Live View stopped", "info")
        except Exception as e:
            self.add_log(f"❌ Live View stop error: {e}", "error")

    def reload_tool(self):
        """Restart current app process to load latest code changes."""
        ans = QMessageBox.question(
            self,
            "Reload Tool",
            "Tool ko restart karke latest updates load karein?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if ans != QMessageBox.Yes:
            return
        try:
            subprocess.Popen([sys.executable] + sys.argv)
            self.add_log("♻️ Reloading tool...", "success")
            QApplication.quit()
        except Exception as e:
            self.add_log(f"❌ Reload failed: {e}", "error")
    
    def custom_tap(self):
        """Tap at custom coordinates once"""
        x = self.tap_x_input.text()
        y = self.tap_y_input.text()
        
        serials = self.target_serials_for_actions()
        self.execute_adb_command(serials, f"input tap {x} {y}", f"Tap ({x},{y})")
    
    def start_custom_tap(self):
        """Tap at custom coordinates with repeats"""
        x = self.tap_x_input.text()
        y = self.tap_y_input.text()
        repeats = self.tap_repeat_spin.value()
        
        serials = self.target_serials_for_actions()
        self.add_log(f"🔄 Tapping ({x},{y}) {repeats} times...", "info")
        
        import time
        from concurrent.futures import ThreadPoolExecutor
        
        def tap_repeat(serial):
            try:
                for i in range(repeats):
                    adb.run_adb(serial, "shell", "input", "tap", x, y)
                    time.sleep(0.3)
                return f"Tapped {repeats} times"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(tap_repeat, serials)
    
    # ==================== SYSTEM ACTIONS ====================

    def _run_system_action_parallel(self, serials: list, title: str, fn):
        """Run a per-device system action and log per serial result."""
        if not serials:
            self.add_log(f"❌ {title}: no target devices", "error")
            return
        from concurrent.futures import ThreadPoolExecutor, as_completed
        self.add_log(f"⚙️ {title} on {len(serials)} device(s)...", "info")
        with ThreadPoolExecutor(max_workers=min(24, max(1, len(serials)))) as executor:
            futures = {executor.submit(fn, s): s for s in serials}
            for fu in as_completed(futures):
                serial = futures[fu]
                try:
                    ok, msg = fu.result()
                    if ok:
                        self.add_log(f"✅ {serial}: {msg}", "success")
                    else:
                        self.add_log(f"❌ {serial}: {msg}", "error")
                except Exception as e:
                    self.add_log(f"❌ {serial}: {e}", "error")
    
    def toggle_flight_mode(self):
        """Classic behavior: quickly enable then disable airplane mode."""
        serials = self.target_serials_for_actions()
        if hasattr(self, "flight_btn"):
            self.flight_btn.setChecked(False)
            self.flight_btn.setText("✈️ Toggle Flight Mode")

        def toggle(serial):
            try:
                adb.run_adb(serial, "shell", "cmd", "connectivity", "airplane-mode", "enable")
                import time
                time.sleep(1.5)
                adb.run_adb(serial, "shell", "cmd", "connectivity", "airplane-mode", "disable")
                return True, "Flight Mode toggled (ON->OFF)"
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Flight Mode", toggle)
    
    def toggle_wifi(self):
        """Set WiFi ON/OFF based on button checked state."""
        serials = self.target_serials_for_actions()
        is_on = bool(getattr(self, "wifi_btn", None) and self.wifi_btn.isChecked())
        if hasattr(self, "wifi_btn"):
            self.wifi_btn.setText("📶 WiFi: ON" if is_on else "📶 WiFi: OFF")

        def set_wifi(serial):
            try:
                adb.run_adb(
                    serial,
                    "shell",
                    "cmd",
                    "wifi",
                    "set-wifi-enabled",
                    "enabled" if is_on else "disabled",
                )
                return True, f"WiFi {'ON' if is_on else 'OFF'}"
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "WiFi", set_wifi)
    
    def toggle_location(self):
        """Set location ON/OFF based on button checked state."""
        serials = self.target_serials_for_actions()
        is_on = bool(getattr(self, "location_btn", None) and self.location_btn.isChecked())
        if hasattr(self, "location_btn"):
            self.location_btn.setText("📍 Location: ON" if is_on else "📍 Location: OFF")

        def set_location(serial):
            try:
                adb.run_adb(serial, "shell", "settings", "put", "secure", "location_mode", "3" if is_on else "0")
                return True, f"Location {'ON' if is_on else 'OFF'}"
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Location", set_location)
    
    def apply_brightness(self):
        """Apply same brightness value to all target phones (uniform behavior)."""
        brightness = self.brightness_slider.value()
        serials = self.target_serials_for_actions()
        
        self.add_log(f"☀️ Setting brightness to {brightness} (0–255)…", "info")
        
        def set_brightness(serial):
            try:
                # Try methods in order; many Android builds block WRITE_SETTINGS.
                ratio = max(0.0, min(1.0, brightness / 255.0))
                attempts = [
                    ("shell", "cmd", "display", "set-brightness", f"{ratio:.3f}"),
                    ("shell", "cmd", "brightness", str(brightness)),
                    ("shell", "settings", "put", "system", "screen_brightness_mode", "0"),
                    ("shell", "settings", "put", "system", "screen_brightness", str(brightness)),
                ]
                last_err = ""
                any_ok = False
                for args in attempts:
                    try:
                        adb.run_adb(serial, *args)
                        any_ok = True
                    except Exception as e:
                        last_err = str(e)
                if any_ok:
                    return True, f"brightness={brightness}"
                return False, last_err or "brightness command blocked by device policy"
            except Exception as e:
                return False, str(e)
        
        max_workers = 3 if (hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked()) else 10
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(set_brightness, s): s for s in serials}
            for fu in as_completed(futures):
                serial = futures[fu]
                try:
                    ok, msg = fu.result()
                    if ok:
                        self.add_log(f"✅ {serial}: brightness={msg}", "success")
                    else:
                        self.add_log(f"❌ {serial}: {msg}", "error")
                except Exception as e:
                    self.add_log(f"❌ {serial}: {e}", "error")

    def toggle_battery_saver(self):
        """Battery saver ON/OFF for all target phones."""
        serials = self.target_serials_for_actions()
        is_on = bool(getattr(self, "battery_saver_btn", None) and self.battery_saver_btn.isChecked())
        if hasattr(self, "battery_saver_btn"):
            self.battery_saver_btn.setText("🔋 Battery Saver: ON" if is_on else "🔋 Battery Saver: OFF")

        def set_battery_saver(serial):
            try:
                # Primary (modern Android)
                adb.run_adb(serial, "shell", "cmd", "power", "set-mode", "1" if is_on else "0")
                # Fallback state sync for OEM variants
                try:
                    adb.run_adb(serial, "shell", "settings", "put", "global", "low_power", "1" if is_on else "0")
                except Exception:
                    pass
                return True, f"Battery Saver {'ON' if is_on else 'OFF'}"
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Battery Saver", set_battery_saver)

    def toggle_screen_timeout_never(self):
        """Set screen timeout never/normal for all target phones."""
        serials = self.target_serials_for_actions()
        is_on = bool(
            getattr(self, "screen_timeout_never_btn", None) and self.screen_timeout_never_btn.isChecked()
        )
        if hasattr(self, "screen_timeout_never_btn"):
            self.screen_timeout_never_btn.setText(
                "🕒 Screen Timeout Never: ON" if is_on else "🕒 Screen Timeout Never: OFF"
            )

        def set_timeout(serial):
            try:
                if is_on:
                    adb.set_stay_awake(serial, True)
                    ok, out = adb.set_screen_timeout(serial, 2147483647)
                    if not ok:
                        return False, out or "failed to set never timeout"
                    return True, "Screen timeout NEVER"
                adb.set_stay_awake(serial, False)
                ok, out = adb.set_screen_timeout(serial, 30000)
                if not ok:
                    return False, out or "failed to set timeout"
                return True, "Screen timeout 30s"
            except Exception as e:
                return False, str(e)

        self._run_system_action_parallel(serials, "Screen Timeout", set_timeout)
    
    def toggle_dnd(self):
        """Toggle Do Not Disturb mode"""
        serials = self.target_serials_for_actions()
        is_on = self.sender().isChecked()
        
        if is_on:
            self.add_log("🔕 Do Not Disturb: ON", "success")
            self.execute_adb_command(serials, "cmd notification set_dnd on", "DND ON")
        else:
            self.add_log("🔕 Do Not Disturb: OFF", "info")
            self.execute_adb_command(serials, "cmd notification set_dnd off", "DND OFF")
    
    def clear_youtube_cache(self):
        """Clear YouTube cache"""
        serials = self.target_serials_for_actions()
        self.add_log("📦 Clearing YouTube Cache...", "info")
        self.execute_adb_command(serials, "pm clear com.google.android.youtube", "YouTube Cache Cleared")
    
    def clear_chrome_cache(self):
        """Clear Chrome cache"""
        serials = self.target_serials_for_actions()
        self.add_log("📦 Clearing Chrome Cache...", "info")
        self.execute_adb_command(serials, "pm clear com.android.chrome", "Chrome Cache Cleared")
    
    def open_default_apps(self):
        """Open default apps settings"""
        serials = self.target_serials_for_actions()
        self.add_log("📱 Opening Default Apps Settings...", "info")
        self.execute_adb_command(serials, "am start -a android.settings.HOME_SETTINGS", "Default Apps Settings")

    def _nekobox_browse_out_dir(self):
        cur = self.nekobox_out_dir.text().strip() or os.path.dirname(os.path.abspath(__file__))
        chosen = QFileDialog.getExistingDirectory(self, "QR PNG output folder", cur)
        if chosen:
            self.nekobox_out_dir.setText(chosen)

    def _nekobox_load_proxy_file(self):
        cur = os.path.dirname(os.path.abspath(__file__))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Proxy list (one host:port:user:pass per line)",
            cur,
            "Text files (*.txt);;All files (*.*)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                self.nekobox_lines_edit.setPlainText(fh.read())
        except OSError as e:
            QMessageBox.warning(self, "NekoBox QR", f"Could not read file:\n{e}")

    def _nekobox_generate_qr_pngs(self):
        lines = self.nekobox_lines_edit.toPlainText().splitlines()
        out = self.nekobox_out_dir.text().strip()
        if not out:
            QMessageBox.warning(self, "NekoBox QR", "Choose an output folder.")
            return
        if not any(nekobox_qr.parse_host_port_user_pass(x) for x in lines):
            QMessageBox.warning(
                self,
                "NekoBox QR",
                "No valid lines. Each line must be:\nhost:port:username:password",
            )
            return
        try:
            n_ok, _written, warns = nekobox_qr.generate_batch_from_lines(lines, Path(out), prefix="nekobox")
        except RuntimeError as e:
            QMessageBox.warning(self, "NekoBox QR", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "NekoBox QR", str(e))
            return
        if not n_ok:
            QMessageBox.warning(self, "NekoBox QR", "No QR files were created.")
            return
        msg = f"Created {n_ok} PNG file(s).\n\nFolder:\n{out}"
        if warns:
            msg += "\n\nSkipped lines:\n" + "\n".join(warns[:10])
            if len(warns) > 10:
                msg += f"\n… and {len(warns) - 10} more."
        QMessageBox.information(self, "NekoBox QR", msg)
        self.add_log(f"NekoBox QR: generated {n_ok} PNG(s) in {out}", "success")

    def _nekobox_open_output_folder(self):
        out = self.nekobox_out_dir.text().strip()
        if not out:
            QMessageBox.warning(self, "NekoBox QR", "Set output folder first.")
            return
        p = Path(out).expanduser()
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "NekoBox QR", f"Could not create folder:\n{e}")
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(p.resolve()))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(p.resolve())])
            else:
                subprocess.Popen(["xdg-open", str(p.resolve())])
        except Exception as e:
            QMessageBox.warning(self, "NekoBox QR", f"Could not open folder:\n{e}")

    def _proxy_audit_browse_input(self):
        cur = os.path.dirname(os.path.abspath(__file__))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Proxy list (host:port:username:password)",
            cur,
            "Text files (*.txt);;All files (*.*)",
        )
        if path:
            self.proxy_audit_input.setText(path)

    def _proxy_audit_browse_output(self):
        cur = self.proxy_audit_out.text().strip() or os.path.dirname(os.path.abspath(__file__))
        chosen = QFileDialog.getExistingDirectory(self, "Proxy audit output folder", cur)
        if chosen:
            self.proxy_audit_out.setText(chosen)

    def _proxy_audit_open_output(self):
        out = self.proxy_audit_out.text().strip()
        if not out:
            QMessageBox.warning(self, "Proxy Audit", "Set output folder first.")
            return
        p = Path(out).expanduser()
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "Proxy Audit", f"Could not create folder:\n{e}")
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(p.resolve()))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(p.resolve())])
            else:
                subprocess.Popen(["xdg-open", str(p.resolve())])
        except Exception as e:
            QMessageBox.warning(self, "Proxy Audit", f"Could not open folder:\n{e}")

    def _proxy_audit_run_from_ui(self):
        in_path = self.proxy_audit_input.text().strip()
        out_dir = self.proxy_audit_out.text().strip()
        if not in_path:
            QMessageBox.warning(self, "Proxy Audit", "Select proxy input file first.")
            return
        inp = Path(in_path).expanduser()
        # Friendly fallback: many users keep file as proxy.txt
        if not inp.exists() and inp.name.lower() == "proxies.txt":
            alt = inp.with_name("proxy.txt")
            if alt.exists():
                inp = alt
                self.proxy_audit_input.setText(str(alt))
        if not inp.exists():
            QMessageBox.warning(self, "Proxy Audit", f"Input file not found:\n{inp}")
            return
        try:
            lines = inp.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            QMessageBox.warning(self, "Proxy Audit", f"Could not read input file:\n{e}")
            return
        valid_count = sum(1 for x in lines if proxy_checker.parse_proxy_line(x))
        if valid_count == 0:
            QMessageBox.warning(self, "Proxy Audit", "No valid lines found (host:port:username:password).")
            return
        outp = Path(out_dir).expanduser()
        outp.mkdir(parents=True, exist_ok=True)
        threads = int(self.proxy_audit_threads.value())
        timeout = float(self.proxy_audit_timeout.value())
        max_latency = float(self.proxy_audit_max_latency.value())
        skip_geo = bool(self.proxy_audit_fast_mode.isChecked())
        dedupe_ip = bool(self.proxy_audit_dedupe_ip.isChecked())

        self.proxy_audit_run_btn.setEnabled(False)
        self.proxy_audit_status_lbl.setText("Status: Running... please wait")
        mode_txt = "FAST" if skip_geo else "FULL"
        dedupe_txt = "ON" if dedupe_ip else "OFF"
        self.add_log(f"Proxy Audit: started ({valid_count} proxies, mode={mode_txt}, dedupe_ip={dedupe_txt})", "info")

        def _work():
            entries = proxy_checker.load_proxies(inp)
            if not entries:
                raise RuntimeError("No valid proxy lines found in input file.")
            proxy_checker.run_sync(
                entries,
                threads=threads,
                timeout=timeout,
                max_latency_ms=max_latency,
                skip_geo=skip_geo,
                dedupe_ip=dedupe_ip,
                dedupe24=False,
                out_dir=outp,
                max_retries=3,
            )
            return outp

        def _on_done(ok: bool, msg: str):
            self.proxy_audit_run_btn.setEnabled(True)
            if ok:
                self.proxy_audit_status_lbl.setText("Status: Done")
                self.add_log(f"Proxy Audit: completed -> {msg}", "success")
                QMessageBox.information(
                    self,
                    "Proxy Audit",
                    "Audit completed.\n\nFiles created:\n"
                    "working_proxies.txt\nbad_proxies.txt\nbest_proxies.txt\nproxy_results.json",
                )
            else:
                self.proxy_audit_status_lbl.setText("Status: Failed")
                self.add_log(f"Proxy Audit failed: {msg}", "error")
                QMessageBox.warning(self, "Proxy Audit", f"Audit failed:\n{msg}")
        
        def _worker_thread():
            try:
                out_path = str(_work())
                QTimer.singleShot(0, lambda: _on_done(True, out_path))
            except Exception as e:
                QTimer.singleShot(0, lambda: _on_done(False, str(e)))

        threading.Thread(target=_worker_thread, daemon=True).start()
    
    def open_settings(self):
        """Open phone settings"""
        serials = self.target_serials_for_actions()
        self.add_log("⚙️ Opening Phone Settings...", "info")
        self.execute_adb_command(serials, "am start -a android.settings.SETTINGS", "Phone Settings")
    
    # ==================== WIRELESS ACTIONS ====================
    
    def connect_wifi_all(self):
        """USB device: tcpip <port from UI> + adb connect <phone LAN IP>:<port> (WiFi-first IP)."""
        devices_all = self.get_all_serials()
        usb_serials = [s for s in devices_all if not self._is_wifi_serial(s)]
        if not usb_serials:
            if devices_all:
                self.add_log(
                    "⚠️ USB serial table mein nahi dikh rahe — sirf WiFi endpoints. "
                    "Auto-reconnect cached IP (wifi_endpoints.json) keepalive se chalega.",
                    "warning",
                )
            else:
                self.add_log("❌ No devices found — pehle Scan Devices (USB).", "error")
            return

        try:
            port = int((self.wifi_port_input.text().strip() if hasattr(self, "wifi_port_input") else "") or "5555")
        except ValueError:
            port = 5555
            self.add_log("⚠️ Port invalid — 5555 use ho raha hai", "warning")

        self.add_log(
            f"📶 WiFi ADB: tcpip {port} + connect for {len(usb_serials)} USB device(s) (UI port={port})...",
            "info",
        )
        self._wifi_reconnect_pause_until = 0.0

        def _run_connect():
            success_count = 0
            newly_connected_count = 0

            def connect_device(serial, tcp_port: int):
                ok, msg = adb.wifi_adb_connect(serial, tcp_port)
                endpoint = ""
                if ok:
                    if self._is_wifi_serial(serial):
                        endpoint = serial.strip()
                    else:
                        m = re.search(r"(\d+\.\d+\.\d+\.\d+:\d+)", str(msg))
                        if m:
                            endpoint = m.group(1)
                        else:
                            ip = adb.device_primary_lan_ip(serial)
                            if ip:
                                endpoint = f"{ip}:{tcp_port}"
                return ok, msg, endpoint

            with ThreadPoolExecutor(max_workers=min(24, max(1, len(usb_serials)))) as executor:
                futures = {executor.submit(connect_device, s, port): s for s in usb_serials}
                for future in as_completed(futures):
                    serial = futures[future]
                    try:
                        ok, msg, endpoint = future.result()
                        if ok:
                            success_count += 1
                            if endpoint:
                                self._wifi_known_endpoints.add(endpoint)
                                if not self._is_wifi_serial(serial):
                                    self._wifi_usb_serial_to_endpoint[serial] = endpoint
                                self._save_wifi_known_endpoints()
                            if "already connected" not in str(msg).lower():
                                newly_connected_count += 1
                            self._log_threadsafe(f"✅ {serial}: {msg}", "success")
                        else:
                            self._log_threadsafe(f"❌ {serial}: {msg}", "error")
                    except Exception as e:
                        self._log_threadsafe(f"❌ {serial}: {e}", "error")

            if success_count > 0:
                if newly_connected_count > 0:
                    self.speak_feedback("USB nikaal lo boss. Phone WiFi se connect ho gaya hai.")
                    self._log_threadsafe("🔊 Jarvis: USB nikaal lo, phone WiFi se connect ho gaya hai", "success")
                else:
                    self.speak_feedback("Boss, phone pehle se WiFi ADB se connected hai.")
                    self._log_threadsafe("🔊 Jarvis: phone pehle se WiFi ADB se connected hai", "info")
            QTimer.singleShot(0, self.scan_devices)

        threading.Thread(target=_run_connect, daemon=True).start()
    
    def disconnect_wifi_all(self):
        """Disconnect wireless ADB sessions (host `adb disconnect`, not per-device shell)."""
        ok, msg = adb.disconnect_all_wifi()
        if ok:
            self._wifi_known_endpoints.clear()
            # USB→IP cache file mein rehti hai taaki baad mein auto-reconnect ho sake;
            # intentional disconnect ke baad ~2 min tak keepalive reconnect storm avoid.
            self._wifi_reconnect_pause_until = time.time() + 120.0
            self._save_wifi_known_endpoints()
            self._refresh_wifi_devices_list([])
            self.add_log(f"📴 WiFi ADB disconnected: {msg}", "success")
        else:
            self.add_log(f"❌ adb disconnect: {msg}", "error")

    def _wifi_keepalive_tick(self):
        """Keep WiFi ADB sessions alive by heartbeat + reconnecting missing endpoints."""
        if not getattr(self, "auto_reconnect_check", None):
            return
        if not self.auto_reconnect_check.isChecked():
            return
        if self._wifi_reconnect_busy:
            return
        if time.time() < float(getattr(self, "_wifi_reconnect_pause_until", 0.0) or 0.0):
            return
        cached_eps = {str(ep) for ep in self._wifi_usb_serial_to_endpoint.values() if self._is_wifi_serial(str(ep))}
        known = sorted(
            {e for e in self._wifi_known_endpoints if self._is_wifi_serial(e)} | cached_eps
        )
        if not known:
            return
        self._wifi_keepalive_tick_n += 1
        # Lightweight endpoint-only health check (avoid heavy adb.list_devices battery lookups).
        online_wifi = set()
        missing = []
        for ep in known:
            try:
                st = (adb.run_adb(ep, "get-state") or "").strip().lower()
                if "device" in st:
                    online_wifi.add(ep)
                else:
                    missing.append(ep)
            except Exception:
                missing.append(ep)
        # Reduce log spam with many devices.
        if self._wifi_keepalive_tick_n % 3 == 0:
            self.add_log(
                f"📶 WiFi keepalive: online={len(online_wifi)} missing={len(missing)} known={len(known)}",
                "info",
            )
        if not missing:
            return

        self._wifi_reconnect_busy = True
        self.add_log(f"📶 Auto-reconnect: trying {len(missing)} endpoint(s)...", "info")
        # Run directly on UI timer tick to avoid cross-thread Qt callback crashes.
        # This command is short and bounded; stability matters more than max speed.
        result = adb.connect_many(missing)
        ok_count = sum(1 for _ep, (ok, _msg) in result.items() if ok)
        fail_count = len(missing) - ok_count
        if fail_count:
            for ep, (ok, msg) in result.items():
                if not ok:
                    st = adb.endpoint_get_state(ep)
                    self.add_log(f"❌ {ep}: {msg} | adb get-state={st!r}", "error")
        self._wifi_reconnect_busy = False
        if ok_count:
            self.add_log(f"✅ WiFi auto-reconnect restored {ok_count}/{len(missing)} endpoint(s)", "success")
            # Avoid full UI rescan storms at scale; periodic manual scan is enough.
    
    # ==================== YOUTUBE ACTIONS ====================
    
    def yt_open(self):
        """Open YouTube app"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Open: no target devices", "error")
            return
        self.add_log("🎬 Opening YouTube...", "info")
        self.phone_queue_u2(serials, "YouTube Open", "Open YouTube")
    
    def yt_kill(self):
        """Kill YouTube app"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Kill: no target devices", "error")
            return
        self.add_log("💀 Killing YouTube...", "info")
        self.execute_adb_command(serials, "am force-stop com.google.android.youtube", "YouTube Killed")
    
    def yt_clear_cache(self):
        """Clear YouTube cache"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Cache: no target devices", "error")
            return
        self.add_log("📦 Clearing YouTube Cache...", "info")
        
        def clear_cache_device(serial):
            try:
                adb.run_adb(serial, "shell", "pm", "clear", "com.google.android.youtube")
                return True, "pm clear success"
            except Exception:
                pass
            try:
                adb.run_adb(serial, "shell", "am", "force-stop", "com.google.android.youtube")
                adb.run_adb(
                    serial,
                    "shell",
                    "am",
                    "start",
                    "-a",
                    "android.settings.APPLICATION_DETAILS_SETTINGS",
                    "-d",
                    "package:com.google.android.youtube",
                )
            except Exception as e:
                return False, f"settings open failed: {e}"

            import time
            time.sleep(1.5)
            d = self._yt_get_u2(serial)
            if not d:
                return False, "uiautomator2 unavailable"

            self._yt_click_by_text_or_desc(d, ["Storage & cache", "Storage", "Storage usage"])
            time.sleep(0.6)
            if self._yt_click_by_text_or_desc(d, ["Clear cache", "CLEAR CACHE"]):
                return True, "clear cache clicked"
            if self._yt_click_by_text_or_desc(d, ["Clear storage", "CLEAR STORAGE", "Clear data", "CLEAR DATA"]):
                time.sleep(0.4)
                self._yt_click_by_text_or_desc(d, ["Delete", "Clear", "OK"])
                return True, "clear data clicked"
            return False, "no clear cache/data button found"

        self._run_system_action_parallel(serials, "YouTube Cache", clear_cache_device)
    
    def yt_quick_search_run(self):
        """Top quick button: only perform YouTube search (no auto-watch)."""
        kw = ""
        if hasattr(self, "yt_quick_search"):
            kw = self.yt_quick_search.text().strip()
        if not kw:
            self.add_log("❌ Enter keyword in Quick search box", "error")
            return
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Search Only: no target devices", "error")
            return
        if hasattr(self, "yt_keyword_input"):
            self.yt_keyword_input.setText(kw)

        self.add_log(f"🔍 Search only: '{kw}'", "info")

        import threading
        def search_only_device(serial):
            try:
                import random
                import time
                adb.run_adb(
                    serial,
                    "shell",
                    "monkey",
                    "-p",
                    "com.google.android.youtube",
                    "-c",
                    "android.intent.category.LAUNCHER",
                    "1",
                )
                time.sleep(random.uniform(2.0, 3.5))
                self._yt_key(serial, ak.KEYCODE_SEARCH)  # open search
                time.sleep(random.uniform(0.5, 1.2))
                adb.run_adb(serial, "shell", "input", "text", kw.replace(" ", "%s"))
                time.sleep(random.uniform(0.4, 0.9))
                self._yt_key(serial, ak.KEYCODE_ENTER)
                self.add_log(f"✅ {serial}: Search complete", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {e}", "error")

        for serial in serials:
            threading.Thread(target=search_only_device, args=(serial,), daemon=True).start()
    
    def yt_keyevent_search(self):
        """KEYCODE_SEARCH = 84 — no coordinates."""
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_SEARCH, "KEYCODE_SEARCH (84)")
    
    def yt_keyevent_media_play_pause(self):
        """KEYCODE_MEDIA_PLAY_PAUSE = 85"""
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_MEDIA_PLAY_PAUSE, "KEYCODE_MEDIA_PLAY_PAUSE (85)")
    
    def yt_keyevent_mute(self):
        """KEYCODE_VOLUME_MUTE = 164"""
        self.execute_keyevent(self.target_serials_for_actions(), ak.KEYCODE_VOLUME_MUTE, "KEYCODE_VOLUME_MUTE (164)")
    
    def yt_search_and_watch(self):
        """Search keyword and watch video with anti-detection"""
        keyword = (self.yt_keyword_input.text() or "").strip()
        if not keyword:
            self.add_log("❌ Please enter search keyword", "error")
            return
        
        watch_time = self.yt_watch_time.value()
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Search & Watch: no target devices", "error")
            return
        
        self.add_log(f"▶️ Searching '{keyword}' and watching for {watch_time}s...", "info")
        
        import threading
        def search_watch_device(serial):
            try:
                import random
                import time
                
                # Human-like random delay before starting
                initial_delay = random.uniform(2, 6)
                time.sleep(initial_delay)
                
                # Open YouTube
                adb.run_adb(serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(random.uniform(3, 5))
                
                # Click search icon
                adb.run_adb(serial, "shell", "input", "tap", "950", "130")
                time.sleep(random.uniform(1, 2))
                
                # Type keyword
                keyword_formatted = keyword.replace(" ", "%s")
                adb.run_adb(serial, "shell", "input", "text", keyword_formatted)
                time.sleep(random.uniform(1.5, 3))
                
                # Press Enter
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                time.sleep(random.uniform(3, 5))
                
                # Click first video
                adb.run_adb(serial, "shell", "input", "tap", "540", "400")
                time.sleep(random.uniform(5, 8))
                
                # Watch for specified time with random scrolling
                elapsed = 0
                while elapsed < watch_time:
                    # Random scroll every 10-20 seconds
                    if elapsed % random.randint(10, 20) == 0:
                        scroll_dir = random.choice(["up", "down"])
                        if scroll_dir == "down":
                            adb.run_adb(serial, "shell", "input", "swipe", 
                                       str(540 + random.randint(-20, 20)), 
                                       str(1400 + random.randint(-20, 20)), 
                                       str(540 + random.randint(-20, 20)), 
                                       str(500 + random.randint(-20, 20)))
                        else:
                            adb.run_adb(serial, "shell", "input", "swipe", 
                                       str(540 + random.randint(-20, 20)), 
                                       str(500 + random.randint(-20, 20)), 
                                       str(540 + random.randint(-20, 20)), 
                                       str(1400 + random.randint(-20, 20)))
                    
                    time.sleep(5)
                    elapsed += 5
                
                self.add_log(f"✅ {serial}: Watched for {watch_time}s", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        # Run all devices in parallel with random delays
        for serial in serials:
            thread = threading.Thread(target=search_watch_device, args=(serial,), daemon=True)
            thread.start()
    
    def yt_watch_url(self):
        """Watch specific YouTube URL with anti-detection"""
        url = self.yt_url_input.text()
        if not url:
            self.add_log("❌ Please enter YouTube URL", "error")
            return
        
        watch_time = self.yt_watch_time.value()
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Watch URL: no target devices", "error")
            return
        
        self.add_log(f"🎯 Watching URL for {watch_time}s...", "info")
        
        import threading
        def watch_url_device(serial):
            try:
                import random
                import time
                
                # Random delay before start
                time.sleep(random.uniform(2, 6))
                
                # Open URL
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url)
                time.sleep(random.uniform(5, 8))
                
                # Watch with random scrolling
                elapsed = 0
                while elapsed < watch_time:
                    if elapsed % random.randint(10, 20) == 0:
                        adb.run_adb(serial, "shell", "input", "swipe", 
                                   str(540 + random.randint(-20, 20)), 
                                   str(1400 + random.randint(-20, 20)), 
                                   str(540 + random.randint(-20, 20)), 
                                   str(500 + random.randint(-20, 20)))
                    time.sleep(5)
                    elapsed += 5
                
                self.add_log(f"✅ {serial}: Watched complete", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=watch_url_device, args=(serial,), daemon=True)
            thread.start()

    def _yt_key(self, serial: str, keycode: int):
        adb.run_adb(serial, "shell", "input", "keyevent", str(int(keycode)))

    def _yt_get_u2(self, serial: str):
        try:
            dev = get_u2_device(serial)
            if dev and dev.ensure_connected():
                return dev.device
        except Exception:
            pass
        return None

    def _yt_click_by_text_or_desc(self, d, candidates: list[str]) -> bool:
        for value in candidates:
            for query in (
                {"text": value},
                {"textContains": value},
                {"description": value},
                {"descriptionContains": value},
            ):
                try:
                    obj = d(**query)
                    if obj.exists:
                        obj.click()
                        return True
                except Exception:
                    pass
        return False

    def _yt_dpad_select_action(self, serial: str, right_steps: int):
        """
        Focus action row and press target action using DPAD.
        Flow: UP -> DOWN -> RIGHT x N -> CENTER.
        """
        import time
        self._yt_key(serial, 19)  # DPAD_UP
        time.sleep(0.2)
        self._yt_key(serial, 20)  # DPAD_DOWN (to action row)
        time.sleep(0.2)
        for _ in range(max(0, right_steps)):
            self._yt_key(serial, 22)  # DPAD_RIGHT
            time.sleep(0.15)
        self._yt_key(serial, 23)      # DPAD_CENTER
    
    def yt_like(self):
        """Like current YouTube video (uses hardened youtube bot flow)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Like: no target devices", "error")
            return
        if hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked():
            serials = serials[:3]
            self.add_log("🐢 Low-load mode ON: running Like on up to 3 devices in this click", "info")
        self.add_log(f"👍 Liking on {len(serials)} device(s)...", "info")
        try:
            self.youtube_bot.like_video(serials)
            for s in serials:
                self.add_log(f"✅ {s}: Like command sent", "success")
        except Exception as e:
            self.add_log(f"❌ Like error: {str(e)}", "error")
    
    def yt_dislike(self):
        """Dislike current YouTube video (uses hardened youtube bot flow)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Dislike: no target devices", "error")
            return
        if hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked():
            serials = serials[:3]
            self.add_log("🐢 Low-load mode ON: running Dislike on up to 3 devices in this click", "info")
        self.add_log(f"👎 Disliking on {len(serials)} device(s)...", "info")
        try:
            self.youtube_bot.dislike_video(serials)
            for s in serials:
                self.add_log(f"✅ {s}: Dislike command sent", "success")
        except Exception as e:
            self.add_log(f"❌ Dislike error: {str(e)}", "error")
    
    def yt_subscribe(self):
        """Subscribe to current channel (uses hardened youtube bot flow)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Subscribe: no target devices", "error")
            return
        if hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked():
            serials = serials[:3]
            self.add_log("🐢 Low-load mode ON: running Subscribe on up to 3 devices in this click", "info")
        self.add_log(f"👤 Subscribing on {len(serials)} device(s)...", "info")
        try:
            self.youtube_bot.subscribe(serials)
            for s in serials:
                self.add_log(f"✅ {s}: Subscribe command sent", "success")
        except Exception as e:
            self.add_log(f"❌ Subscribe error: {str(e)}", "error")

    def yt_bell_all(self):
        """Press bell icon and set channel notification to All."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Bell: no target devices", "error")
            return
        if hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked():
            serials = serials[:3]
            self.add_log("🐢 Low-load mode ON: running Bell on up to 3 devices in this click", "info")
        self.add_log(f"🔔 Setting bell=All on {len(serials)} device(s)...", "info")
        try:
            self.youtube_bot.enable_bell(serials, mode="all")
            for s in serials:
                self.add_log(f"✅ {s}: Bell (All) command sent", "success")
        except Exception as e:
            self.add_log(f"❌ Bell error: {str(e)}", "error")
    
    def yt_comment(self):
        """Post comment with anti-detection"""
        if not hasattr(self, "yt_comment_input"):
            self.add_log("⚠️ Comment section removed from YouTube tab", "info")
            return
        comment = self.yt_comment_input.toPlainText()
        if not comment:
            self.add_log("❌ Please enter comment text", "error")
            return
        
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Comment: no target devices", "error")
            return
        self.add_log("💬 Posting comment (anti-detection mode)...", "info")
        
        import threading
        def comment_device(serial):
            try:
                import random
                import time
                
                # Random delay 8-30 seconds
                delay = random.uniform(8, 30)
                time.sleep(delay)
                
                # Scroll to comments section
                adb.run_adb(serial, "shell", "input", "swipe", 
                           str(540 + random.randint(-10, 10)), 
                           str(1500 + random.randint(-10, 10)), 
                           str(540 + random.randint(-10, 10)), 
                           str(500 + random.randint(-10, 10)))
                time.sleep(random.uniform(2, 3))
                
                # Tap comment box
                adb.run_adb(serial, "shell", "input", "tap", 
                           str(400 + random.randint(-5, 5)), 
                           str(1750 + random.randint(-5, 5)))
                time.sleep(random.uniform(1.5, 2.5))
                
                # Type comment
                comment_formatted = comment.replace(" ", "%s")
                adb.run_adb(serial, "shell", "input", "text", comment_formatted)
                time.sleep(random.uniform(1, 2))
                
                # Tap send
                adb.run_adb(serial, "shell", "input", "tap", 
                           str(1020 + random.randint(-5, 5)), 
                           str(120 + random.randint(-5, 5)))
                
                self.add_log(f"✅ {serial}: Commented (delay: {delay:.1f}s)", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=comment_device, args=(serial,), daemon=True)
            thread.start()
    
    def yt_skip_ad(self):
        """Skip ad with short watchdog loop + selector first, tap fallback."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Skip Ad: no target devices", "error")
            return
        self.add_log("⏭️ Skipping ad...", "info")
        
        def skip_ad_device(serial):
            try:
                import time
                d = self._yt_get_u2(serial)
                end = time.time() + 20
                while time.time() < end:
                    if d and self._yt_click_by_text_or_desc(d, ["Skip", "Skip Ad", "Skip ads"]):
                        return "Ad skipped (selector)"
                    adb.run_adb(serial, "shell", "input", "tap", "950", "1850")
                    time.sleep(2)
                return "No skippable ad found"
            except Exception as e:
                return f"Error: {str(e)}"
        
        max_workers = 3 if (hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked()) else 10
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(skip_ad_device, s): s for s in serials}
            for fu in as_completed(futures):
                serial = futures[fu]
                result = fu.result()
                if isinstance(result, str) and result.startswith("Error:"):
                    self.add_log(f"❌ {serial}: {result}", "error")
                else:
                    self.add_log(f"✅ {serial}: {result}", "success")
    
    def yt_force_144p(self):
        """Force 144p using sequential text-navigation (fallback taps)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Force 144p: no target devices", "error")
            return
        self.add_log("📺 Forcing 144p quality...", "info")
        
        def force_144p_device(serial):
            try:
                import time
                d = self._yt_get_u2(serial)
                if d:
                    self._yt_click_by_text_or_desc(d, ["More options", "Settings", "Player options"])
                    time.sleep(0.6)
                    if self._yt_click_by_text_or_desc(d, ["Quality"]):
                        time.sleep(0.6)
                        self._yt_click_by_text_or_desc(d, ["Advanced"])
                        time.sleep(0.6)
                        if self._yt_click_by_text_or_desc(d, ["144p"]):
                            return "Quality set to 144p (selector)"

                adb.run_adb(serial, "shell", "input", "tap", "1020", "130")
                time.sleep(0.8)
                adb.run_adb(serial, "shell", "input", "tap", "540", "900")
                time.sleep(0.8)
                adb.run_adb(serial, "shell", "input", "tap", "540", "1200")
                return "Quality set to 144p (fallback)"
            except Exception as e:
                return f"Error: {str(e)}"
        
        max_workers = 3 if (hasattr(self, "yt_low_load_check") and self.yt_low_load_check.isChecked()) else 10
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(force_144p_device, s): s for s in serials}
            for fu in as_completed(futures):
                serial = futures[fu]
                result = fu.result()
                if isinstance(result, str) and result.startswith("Error:"):
                    self.add_log(f"❌ {serial}: {result}", "error")
                else:
                    self.add_log(f"✅ {serial}: {result}", "success")
    
    def yt_check_notifications(self):
        """Open YouTube notifications feed (intent/url + selector fallback)."""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ Check Notifications: no target devices", "error")
            return
        self.add_log("🔔 Opening YouTube notifications...", "info")
        
        def check_notif_device(serial):
            try:
                import time
                # 1) Try direct notifications feed URL in YouTube app.
                adb.open_url(serial, "https://m.youtube.com/feed/notifications")
                time.sleep(2.0)

                d = self._yt_get_u2(serial)
                if d and self._yt_click_by_text_or_desc(d, ["Notifications", "Notification"]):
                    return "Notifications opened (selector)"

                # 2) Open YouTube home and tap top-right bell-ish zone fallback.
                adb.open_youtube(serial)
                time.sleep(1.5)
                try:
                    w_h = adb.run_adb(serial, "shell", "wm", "size")
                    m = re.search(r"(\\d+)x(\\d+)", w_h or "")
                    if m:
                        w = int(m.group(1)); h = int(m.group(2))
                        x = int(w * 0.90); y = int(h * 0.08)
                        adb.run_adb(serial, "shell", "input", "tap", str(x), str(y))
                    else:
                        adb.run_adb(serial, "shell", "input", "tap", "950", "140")
                except Exception:
                    adb.run_adb(serial, "shell", "input", "tap", "950", "140")
                return "Notifications opened (fallback)"
            except Exception as e:
                return f"Error: {str(e)}"
        
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(check_notif_device, s): s for s in serials}
            for fu in as_completed(futures):
                serial = futures[fu]
                result = fu.result()
                if isinstance(result, str) and result.startswith("Error:"):
                    self.add_log(f"❌ {serial}: {result}", "error")
                else:
                    self.add_log(f"✅ {serial}: {result}", "success")
    
    def yt_home(self):
        """Go to YouTube home"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Home: no target devices", "error")
            return
        self.add_log("🏠 Going to YouTube Home...", "info")
        self.execute_adb_command(serials, "input keyevent KEYCODE_BACK", "YouTube Home")
    
    def yt_scroll_up(self):
        """Scroll up in YouTube"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Scroll Up: no target devices", "error")
            return
        
        import random
        x = 540 + random.randint(-20, 20)
        y1 = 1400 + random.randint(-20, 20)
        y2 = 600 + random.randint(-20, 20)
        
        self.add_log("⬆️ Scrolling up...", "info")
        self.execute_adb_command(serials, f"input swipe {x} {y1} {x} {y2}", "Scroll Up")
    
    def yt_scroll_down(self):
        """Scroll down in YouTube"""
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ YouTube Scroll Down: no target devices", "error")
            return
        
        import random
        x = 540 + random.randint(-20, 20)
        y1 = 600 + random.randint(-20, 20)
        y2 = 1400 + random.randint(-20, 20)
        
        self.add_log("⬇️ Scrolling down...", "info")
        self.execute_adb_command(serials, f"input swipe {x} {y1} {x} {y2}", "Scroll Down")
    
    # ==================== WARMUP ACTIONS ====================
    
    def start_warmup(self):
        """Start channel warmup with keyword pool"""
        self.warmup_stop_event.clear()
        # Get keywords
        keywords_text = self.keyword_pool_input.toPlainText().strip()
        if not keywords_text:
            self.add_log("❌ Please enter keywords", "error")
            return
        
        keywords = [k.strip() for k in keywords_text.split('\n') if k.strip()]
        warmup_type = self.warmup_type_combo.currentText()
        videos_per_keyword = self.warmup_videos_spin.value()
        watch_duration = self.warmup_watch_time.value()
        max_keywords = self.warmup_max_keywords.value()
        delay_between = self.warmup_delay_spin.value()
        
        # Limit keywords
        keywords_to_use = keywords[:max_keywords]
        
        serials = self.target_serials_for_actions()
        
        self.add_log(f"🔥 Starting warmup: {len(keywords_to_use)} keywords, type: {warmup_type}", "success")
        
        # Update stats
        self.warmup_stats_label.setText(
            f"Status: Running\n"
            f"Keywords: {len(keywords_to_use)}\n"
            f"Videos/keyword: {videos_per_keyword}\n"
            f"Watch time: {watch_duration}s\n"
            f"Started: {datetime.now().strftime('%H:%M:%S')}"
        )
        
        import threading
        import random
        import time
        
        def warmup_device(serial):
            try:
                import random
                import time
                
                videos_watched = 0
                keywords_processed = 0
                start_time = time.time()
                
                # === HYBRID RANDOMIZATION (Option 3) ===
                # 1. Random keyword subset per device
                num_keywords_to_use = random.randint(3, min(len(keywords), max_keywords))
                device_keywords = random.sample(keywords_to_use, num_keywords_to_use)
                random.shuffle(device_keywords)  # Random order
                
                # 2. Random videos per keyword (variation ±1)
                device_videos_per_keyword = max(1, videos_per_keyword + random.randint(-1, 1))
                
                # 3. Random watch time (±20% variation)
                device_watch_time = int(watch_duration * random.uniform(0.8, 1.2))
                
                # 4. Random delays (±30% variation)
                device_delay = delay_between * random.uniform(0.7, 1.3)
                
                # Random initial delay (anti-detection)
                initial_delay = random.uniform(5, 15)
                self.add_log(f"{serial}: Using {len(device_keywords)} keywords, {device_watch_time}s/video", "info")
                time.sleep(initial_delay)
                
                for keyword in device_keywords:
                    if self.warmup_stop_event.is_set():
                        self.add_log(f"⏹️ {serial}: warmup stopped by user", "info")
                        return
                    if warmup_type in ["Keyword Search Warmup", "Mixed Warmup (Search + Feed)"]:
                        # Search keyword
                        adb.run_adb(serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1")
                        time.sleep(random.uniform(3, 5))
                        
                        # Click search
                        adb.run_adb(serial, "shell", "input", "tap", "950", "130")
                        time.sleep(random.uniform(1, 2))
                        
                        # Type keyword
                        keyword_formatted = keyword.replace(" ", "%s")
                        adb.run_adb(serial, "shell", "input", "text", keyword_formatted)
                        time.sleep(random.uniform(1.5, 3))
                        
                        # Press Enter
                        adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                        time.sleep(random.uniform(3, 5))
                        
                        # Watch videos
                        for video_num in range(device_videos_per_keyword):
                            if self.warmup_stop_event.is_set():
                                return
                            # Click video
                            y_pos = 350 + (video_num * 200)
                            adb.run_adb(serial, "shell", "input", "tap", 
                                       str(540 + random.randint(-20, 20)), 
                                       str(y_pos + random.randint(-10, 10)))
                            time.sleep(random.uniform(5, 8))
                            
                            # Watch for duration with variation
                            watch_time = device_watch_time + random.randint(-5, 5)
                            elapsed = 0
                            while elapsed < watch_time:
                                if self.warmup_stop_event.is_set():
                                    return
                                # Random scroll
                                if elapsed % random.randint(10, 20) == 0:
                                    adb.run_adb(serial, "shell", "input", "swipe",
                                               str(540 + random.randint(-20, 20)),
                                               str(1400 + random.randint(-20, 20)),
                                               str(540 + random.randint(-20, 20)),
                                               str(500 + random.randint(-20, 20)))
                                time.sleep(5)
                                elapsed += 5
                            
                            videos_watched += 1
                            self.add_log(f"{serial}: Watched video {video_num + 1} for '{keyword}'", "success")
                            
                            # Back to search results
                            adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_BACK")
                            time.sleep(random.uniform(2, 4))
                    
                    if warmup_type in ["Notification Feed Warmup", "Mixed Warmup (Search + Feed)"]:
                        # Browse YouTube homepage
                        adb.run_adb(serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1")
                        time.sleep(random.uniform(3, 5))
                        
                        # Scroll through feed
                        for _ in range(random.randint(5, 10)):
                            adb.run_adb(serial, "shell", "input", "swipe",
                                       str(540 + random.randint(-20, 20)),
                                       str(1500 + random.randint(-20, 20)),
                                       str(540 + random.randint(-20, 20)),
                                       str(600 + random.randint(-20, 20)))
                            time.sleep(random.uniform(2, 4))
                    
                    keywords_processed += 1
                    
                    # Delay between keywords (with variation)
                    delay = device_delay + random.uniform(-2, 3)
                    self.add_log(f"{serial}: Waiting {delay:.1f}s before next keyword...", "info")
                    time.sleep(delay)
                
                elapsed_time = time.time() - start_time
                hours, remainder = divmod(elapsed_time, 3600)
                minutes, seconds = divmod(remainder, 60)
                
                self.add_log(f"✅ {serial}: Warmup complete! {keywords_processed} keywords, {videos_watched} videos", "success")
                
                # Update stats
                self.warmup_stats_label.setText(
                    f"Status: Complete\n"
                    f"Keywords processed: {keywords_processed}\n"
                    f"Videos watched: {videos_watched}\n"
                    f"Time elapsed: {int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
                )
                
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        # Run all devices in parallel with random delays
        for serial in serials:
            thread = threading.Thread(target=warmup_device, args=(serial,))
            thread.start()
    
    def stop_warmup(self):
        """Signal running warmup threads to exit (best-effort)."""
        self.warmup_stop_event.set()
        self.add_log("⏹️ Warmup stop requested — threads will exit at next safe point", "info")
        self.warmup_stats_label.setText(
            f"Status: Stopped\n"
            f"Keywords processed: 0\n"
            f"Videos watched: 0\n"
            f"Time elapsed: 00:00:00"
        )
    
    # ==================== APP ACTIONS ====================
    
    def open_telegram(self):
        self.add_log("💬 Opening Telegram...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "org.telegram.messenger")
    
    def open_quora(self):
        self.add_log("📝 Opening Quora...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.quora.android")
    
    def open_linkedin(self):
        self.add_log("💼 Opening LinkedIn...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.linkedin.android")
    
    def open_instagram(self):
        self.add_log("📸 Opening Instagram...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.instagram.android")
    
    def open_twitter(self):
        self.add_log("🐦 Opening Twitter...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.twitter.android")
    
    def open_facebook(self):
        self.add_log("📘 Opening Facebook...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.facebook.katana")
    
    def open_gmail(self):
        self.add_log("📧 Opening Gmail...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.google.android.gm")
    
    def open_tiktok(self):
        self.add_log("🎵 Opening TikTok...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, "com.zhiliaoapp.musically")
    
    def install_apk(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select APK", "", "APK Files (*.apk)")
        if file_path:
            self.add_log(f"📦 Installing APK: {file_path}", "info")
            serials = self.target_serials_for_actions()
            self.app_manager.install_apk(serials, file_path)
    
    def uninstall_app(self):
        package, ok = QInputDialog.getText(self, "Uninstall App", "Enter package name:")
        if ok and package:
            self.add_log(f"🗑️ Uninstalling: {package}", "info")
            serials = self.target_serials_for_actions()
            self.app_manager.uninstall_app(serials, package)

    def _superproxy_pkg(self) -> str:
        p = (
            self.superproxy_package_input.text().strip()
            if hasattr(self, "superproxy_package_input")
            else ""
        )
        return p or "com.scheler.superproxy"

    def superproxy_open_app(self):
        pkg = self._superproxy_pkg()
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ SuperProxy: koi target device nahi", "error")
            return
        self.add_log(f"📲 SuperProxy open: {pkg} ({len(serials)} device(s))", "info")
        threading.Thread(
            target=lambda p=pkg, ser=list(serials): self._superproxy_thread_open(p, ser),
            daemon=True,
        ).start()

    def _superproxy_thread_open(self, pkg: str, serials: list):
        try:
            self.app_manager.open_app(serials, pkg)
            self._log_threadsafe(f"✅ SuperProxy open sent: {pkg} → {len(serials)} device(s)", "success")
        except Exception as e:
            self._log_threadsafe(f"❌ SuperProxy open: {e}", "error")

    def superproxy_start_proxy(self):
        pkg = self._superproxy_pkg()
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ SuperProxy Start: koi target device nahi", "error")
            return
        self.add_log(f"▶️ SuperProxy start (UI tap): {pkg} ({len(serials)} device(s))", "info")
        threading.Thread(
            target=lambda p=pkg, ser=list(serials): self._superproxy_thread_start(p, ser),
            daemon=True,
        ).start()

    def _superproxy_try_ui_start(self, serial: str, pkg: str) -> tuple[bool, str]:
        u = get_u2_device(serial)
        if not u.ensure_connected():
            return (
                False,
                "UIAutomator2 connect fail — try: python -m uiautomator2 init --serial <DEVICE>",
            )
        d = u.device
        try:
            try:
                d.app_start(pkg, stop=False)
            except TypeError:
                d.app_start(pkg)
        except Exception as e:
            return False, f"app_start: {e}"
        time.sleep(2.0)
        for txt in (
            "Start",
            "START",
            "Connect",
            "CONNECT",
            "Turn on",
            "Enable",
            "Start VPN",
        ):
            try:
                el = d(text=txt)
                if el.wait(timeout=1.8):
                    el.click()
                    return True, f"clicked text={txt!r}"
            except Exception:
                continue
        for txt in ("Start", "Connect", "Start VPN", "Turn on", "Proxy", "VPN"):
            try:
                el = d(description=txt)
                if el.wait(timeout=1.2):
                    el.click()
                    return True, f"clicked description={txt!r}"
            except Exception:
                continue
        return (
            False,
            "Start/Connect control match nahi hua — screen on + app foreground; "
            "English UI / manual Connect try karo",
        )

    def _superproxy_thread_start(self, pkg: str, serials: list):
        def one(serial: str):
            ok, msg = self._superproxy_try_ui_start(serial, pkg)
            if ok:
                self._log_threadsafe(f"✅ {serial}: {msg}", "success")
            else:
                self._log_threadsafe(f"⚠️ {serial}: {msg}", "error")

        with ThreadPoolExecutor(max_workers=min(12, max(1, len(serials)))) as ex:
            list(ex.map(one, serials))

    def superproxy_stop_proxy(self):
        pkg = self._superproxy_pkg()
        serials = self.target_serials_for_actions()
        if not serials:
            self.add_log("❌ SuperProxy Stop: koi target device nahi", "error")
            return
        self.add_log(f"⏹️ SuperProxy stop (force-stop): {pkg}", "info")
        threading.Thread(
            target=lambda p=pkg, ser=list(serials): self._superproxy_thread_stop(p, ser),
            daemon=True,
        ).start()

    def _superproxy_thread_stop(self, pkg: str, serials: list):
        def one(serial: str):
            try:
                adb.run_adb(serial, "shell", "am", "force-stop", pkg)
                return f"force-stop {pkg}"
            except Exception as e:
                return str(e)

        with ThreadPoolExecutor(max_workers=min(16, max(1, len(serials)))) as ex:
            futures = {ex.submit(one, s): s for s in serials}
            for fut, s in futures.items():
                try:
                    r = fut.result()
                    self._log_threadsafe(f"✅ {s}: {r}", "success")
                except Exception as e:
                    self._log_threadsafe(f"❌ {s}: {e}", "error")
    
    # ==================== BROWSER ACTIONS ====================
    
    # ==================== BROWSER ACTIONS ====================
    
    def open_browser(self, package="com.android.chrome"):
        """Open selected browser"""
        browser_name = package.split('.')[-1].title()
        self.add_log(f"🌐 Opening {browser_name}...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.open_app(serials, package)
    
    def browser_google_search(self):
        """Google search in browser"""
        query, ok = QInputDialog.getText(self, "Google Search", "Enter search query:")
        if not ok or not query:
            return
        
        self.add_log(f"🔍 Google Search: {query}", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def search_device(serial):
            try:
                # Random delay
                time.sleep(random.uniform(2, 5))
                
                # Open Chrome
                adb.run_adb(serial, "shell", "monkey", "-p", "com.android.chrome", "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(random.uniform(3, 5))
                
                # Click address bar
                adb.run_adb(serial, "shell", "input", "tap", "540", "200")
                time.sleep(random.uniform(1, 2))
                
                # Type query
                query_formatted = query.replace(" ", "%s")
                adb.run_adb(serial, "shell", "input", "text", query_formatted)
                time.sleep(random.uniform(1, 2))
                
                # Press Enter
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                
                self.add_log(f"✅ {serial}: Searched '{query}'", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=search_device, args=(serial,))
            thread.start()
    
    def browser_open_url(self):
        """Open URL in browser"""
        url, ok = QInputDialog.getText(self, "Open URL", "Enter URL:")
        if not ok or not url:
            return
        
        if not url.startswith("http"):
            url = "https://" + url
        
        self.add_log(f"🔗 Opening: {url}", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def open_device(serial):
            try:
                time.sleep(random.uniform(2, 5))
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url)
                self.add_log(f"✅ {serial}: Opened {url}", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=open_device, args=(serial,))
            thread.start()
    
    def browser_scroll_up(self):
        """Scroll up in browser"""
        self.add_log("⬆️ Scrolling up...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        
        def scroll_device(serial):
            try:
                x = 540 + random.randint(-50, 50)
                y_start = 1400 + random.randint(-50, 50)
                y_end = 600 + random.randint(-50, 50)
                adb.run_adb(serial, "shell", "input", "swipe", str(x), str(y_start), str(x), str(y_end))
                self.add_log(f"✅ {serial}: Scrolled up", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=scroll_device, args=(serial,))
            thread.start()
    
    def browser_scroll_down(self):
        """Scroll down in browser"""
        self.add_log("⬇️ Scrolling down...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        
        def scroll_device(serial):
            try:
                x = 540 + random.randint(-50, 50)
                y_start = 600 + random.randint(-50, 50)
                y_end = 1400 + random.randint(-50, 50)
                adb.run_adb(serial, "shell", "input", "swipe", str(x), str(y_start), str(x), str(y_end))
                self.add_log(f"✅ {serial}: Scrolled down", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=scroll_device, args=(serial,))
            thread.start()
    
    def browser_go_back(self):
        """Go back in browser"""
        self.add_log("⬅️ Going back...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def back_device(serial):
            try:
                time.sleep(random.uniform(0.5, 1.5))
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_BACK")
                self.add_log(f"✅ {serial}: Went back", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=back_device, args=(serial,))
            thread.start()
    
    def browser_go_home(self):
        """Go to browser home page"""
        self.add_log("🏠 Going to home page...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def home_device(serial):
            try:
                time.sleep(random.uniform(1, 2))
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_HOME")
                time.sleep(random.uniform(1, 2))
                adb.run_adb(serial, "shell", "monkey", "-p", "com.android.chrome", "-c", "android.intent.category.LAUNCHER", "1")
                self.add_log(f"✅ {serial}: Opened browser home", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=home_device, args=(serial,))
            thread.start()
    
    def browser_refresh(self):
        """Refresh current page"""
        self.add_log("🔄 Refreshing page...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def refresh_device(serial):
            try:
                time.sleep(random.uniform(1, 2))
                # Swipe down to refresh
                adb.run_adb(serial, "shell", "input", "swipe", "540", "300", "540", "900")
                self.add_log(f"✅ {serial}: Refreshed", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=refresh_device, args=(serial,))
            thread.start()
    
    def browser_next_post(self):
        """Navigate to next post/article"""
        self.add_log("⏭️ Going to next post...", "info")
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def next_device(serial):
            try:
                # Scroll down to find next post
                time.sleep(random.uniform(1, 2))
                for _ in range(random.randint(2, 4)):
                    adb.run_adb(serial, "shell", "input", "swipe",
                               str(540 + random.randint(-50, 50)),
                               str(1400 + random.randint(-50, 50)),
                               str(540 + random.randint(-50, 50)),
                               str(600 + random.randint(-50, 50)))
                    time.sleep(random.uniform(1, 2))
                
                # Click on next article
                adb.run_adb(serial, "shell", "input", "tap",
                           str(540 + random.randint(-100, 100)),
                           str(800 + random.randint(-100, 100)))
                
                self.add_log(f"✅ {serial}: Opened next post", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=next_device, args=(serial,))
            thread.start()
    
    def browser_clear_cache(self):
        """Clear browser cache"""
        self.add_log("📝 Clearing browser cache...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.clear_app_data(serials, "com.android.chrome", cache_only=True)
    
    def browser_clear_cookies(self):
        """Clear browser cookies"""
        self.add_log("🍪 Clearing browser cookies...", "info")
        # Navigate to Chrome settings → Privacy → Clear cookies
        serials = self.target_serials_for_actions()
        # Implementation depends on Chrome UI automation
        self.add_log("ℹ️ Manual: Chrome Settings → Privacy → Clear cookies", "info")
    
    def browser_clear_history(self):
        """Clear browser history"""
        self.add_log("📦 Clearing browser history...", "info")
        serials = self.target_serials_for_actions()
        # Implementation depends on Chrome UI automation
        self.add_log("ℹ️ Manual: Chrome Settings → History → Clear browsing data", "info")
    
    def browser_clear_all(self):
        """Clear all browser data"""
        self.add_log("🔒 Clearing all browser data...", "info")
        serials = self.target_serials_for_actions()
        self.app_manager.clear_app_data(serials, "com.android.chrome", cache_only=False)
    
    def browser_search_and_visit(self):
        """Search Google and click first result"""
        query, ok = QInputDialog.getText(self, "Search & Visit", "Enter search query:")
        if not ok or not query:
            return
        
        duration = self.browser_visit_duration.value()
        self.add_log(f"🎯 Searching '{query}' and visiting result for {duration}s...", "info")
        
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def search_visit_device(serial):
            try:
                # Random initial delay
                time.sleep(random.uniform(3, 7))
                
                # Open Chrome
                adb.run_adb(serial, "shell", "monkey", "-p", "com.android.chrome", "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(random.uniform(3, 5))
                
                # Click address bar
                adb.run_adb(serial, "shell", "input", "tap", "540", "200")
                time.sleep(random.uniform(1, 2))
                
                # Type query
                query_formatted = query.replace(" ", "%s")
                adb.run_adb(serial, "shell", "input", "text", query_formatted)
                time.sleep(random.uniform(1, 2))
                
                # Press Enter
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                time.sleep(random.uniform(3, 5))
                
                # Click first result
                adb.run_adb(serial, "shell", "input", "tap",
                           str(540 + random.randint(-100, 100)),
                           str(500 + random.randint(-50, 50)))
                time.sleep(random.uniform(3, 5))
                
                # Visit for duration with random scrolling
                elapsed = 0
                while elapsed < duration:
                    if elapsed % random.randint(10, 20) == 0:
                        adb.run_adb(serial, "shell", "input", "swipe",
                                   str(540 + random.randint(-50, 50)),
                                   str(1400 + random.randint(-50, 50)),
                                   str(540 + random.randint(-50, 50)),
                                   str(600 + random.randint(-50, 50)))
                    time.sleep(5)
                    elapsed += 5
                
                # Track visited URL
                url = f"google.com/search?q={query}"
                if hasattr(self, 'visited_urls_display'):
                    current = self.visited_urls_display.toPlainText()
                    self.visited_urls_display.setText(f"{current}\n{url} - {time.strftime('%H:%M:%S')}")
                
                self.add_log(f"✅ {serial}: Visited search result for {duration}s", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=search_visit_device, args=(serial,))
            thread.start()
    
    def browser_visit_custom_url(self):
        """Visit custom URL for set duration"""
        url = self.browser_url_input.text()
        if not url:
            self.add_log("❌ Please enter URL", "error")
            return
        
        if not url.startswith("http"):
            url = "https://" + url
        
        duration = self.browser_visit_duration.value()
        self.add_log(f"🔗 Visiting {url} for {duration}s...", "info")
        
        serials = self.target_serials_for_actions()
        
        import threading
        import random
        import time
        
        def visit_device(serial):
            try:
                # Random initial delay
                time.sleep(random.uniform(3, 7))
                
                # Open URL
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url)
                time.sleep(random.uniform(3, 5))
                
                # Visit for duration with random scrolling
                elapsed = 0
                while elapsed < duration:
                    if elapsed % random.randint(10, 20) == 0:
                        adb.run_adb(serial, "shell", "input", "swipe",
                                   str(540 + random.randint(-50, 50)),
                                   str(1400 + random.randint(-50, 50)),
                                   str(540 + random.randint(-50, 50)),
                                   str(600 + random.randint(-50, 50)))
                    time.sleep(5)
                    elapsed += 5
                
                # Track visited URL
                if hasattr(self, 'visited_urls_display'):
                    current = self.visited_urls_display.toPlainText()
                    self.visited_urls_display.setText(f"{current}\n{url} - {time.strftime('%H:%M:%S')}")
                
                self.add_log(f"✅ {serial}: Visited {url} for {duration}s", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=visit_device, args=(serial,))
            thread.start()
    
    # ==================== ADSENSE ACTIONS ====================
    
    def adsense_add_website(self):
        """Add website to list"""
        url = self.adsense_add_url_input.text().strip()
        if not url:
            self.add_log("❌ Please enter website URL", "error")
            return
        
        # Add https if missing
        if not url.startswith("http"):
            url = "https://" + url
        
        # Check for duplicates
        if url in self.adsense_websites:
            self.add_log(f"⚠️ Website already added: {url}", "warning")
            return
        
        # Add to list
        self.adsense_websites.append(url)
        self.adsense_add_url_input.clear()
        
        # Update display
        self.adsense_refresh_list()
        
        self.add_log(f"✅ Added website: {url}", "success")
    
    def adsense_remove_website(self):
        """Remove selected website from list"""
        cursor = self.adsense_website_list.textCursor()
        selected_text = cursor.selectedText()
        
        if not selected_text:
            self.add_log("❌ Please select a website to remove", "error")
            return
        
        # Extract URL from selected text
        url = selected_text.split(" - ")[0].strip()
        
        if url in self.adsense_websites:
            self.adsense_websites.remove(url)
            self.adsense_refresh_list()
            self.add_log(f"🗑️ Removed website: {url}", "info")
        else:
            self.add_log(f"❌ Website not found: {url}", "error")
    
    def adsense_refresh_list(self):
        """Refresh website list display"""
        if not self.adsense_websites:
            self.adsense_website_list.setPlainText("No websites added yet...")
            return
        
        display_text = "\n".join([f"{i+1}. {url}" for i, url in enumerate(self.adsense_websites)])
        self.adsense_website_list.setPlainText(display_text)
    
    def adsense_send_traffic(self):
        """Send traffic to websites with anti-detection"""
        if not self.adsense_websites:
            self.add_log("❌ Please add websites first", "error")
            return
        
        duration = self.adsense_duration.value()
        random_selection = self.adsense_random_check.isChecked()
        
        serials = self.target_serials_for_actions()
        
        self.add_log(f"🚀 Sending traffic to {len(self.adsense_websites)} websites...", "success")
        
        import threading
        import random
        import time
        
        def traffic_device(serial):
            try:
                # Random initial delay
                initial_delay = random.uniform(3, 8)
                time.sleep(initial_delay)
                
                # Select website
                if random_selection:
                    # Each phone gets random website
                    website = random.choice(self.adsense_websites)
                else:
                    # All phones get same website (first one)
                    website = self.adsense_websites[0]
                
                # Random visit duration (±20% variation)
                device_duration = int(duration * random.uniform(0.8, 1.2))
                
                # Open Chrome with website
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", website)
                time.sleep(random.uniform(3, 5))
                
                # Visit for duration with human-like scrolling
                elapsed = 0
                scroll_count = 0
                while elapsed < device_duration:
                    # Random scrolling
                    if elapsed % random.randint(8, 15) == 0:
                        scroll_direction = random.choice(["up", "down"])
                        x = 540 + random.randint(-50, 50)
                        
                        if scroll_direction == "down":
                            y_start = 600 + random.randint(-50, 50)
                            y_end = 1400 + random.randint(-50, 50)
                        else:
                            y_start = 1400 + random.randint(-50, 50)
                            y_end = 600 + random.randint(-50, 50)
                        
                        adb.run_adb(serial, "shell", "input", "swipe",
                                   str(x), str(y_start), str(x), str(y_end))
                        scroll_count += 1
                    
                    time.sleep(5)
                    elapsed += 5
                
                # Track visited website
                if hasattr(self, 'adsense_visited_display'):
                    current = self.adsense_visited_display.toPlainText()
                    timestamp = time.strftime('%H:%M:%S')
                    new_entry = f"{serial}: {website} ({device_duration}s, {scroll_count} scrolls) - {timestamp}"
                    
                    if current and current != "Visited websites will appear here with device info...":
                        self.adsense_visited_display.setText(f"{current}\n{new_entry}")
                    else:
                        self.adsense_visited_display.setText(new_entry)
                
                self.add_log(f"✅ {serial}: Visited {website} for {device_duration}s ({scroll_count} scrolls)", "success")
                
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        # Run all devices in parallel
        for serial in serials:
            thread = threading.Thread(target=traffic_device, args=(serial,))
            thread.start()
    
    # ==================== SCHEDULER ACTIONS ====================
    
    # ==================== YT SCHEDULER ACTIONS ====================
    
    def start_yt_scheduler(self):
        """Start YouTube Scheduler"""
        if not self.yt_scheduler_enable.isChecked():
            self.add_log("❌ Please enable scheduler first", "error")
            return
        
        # Validate inputs
        start_time = self.yt_start_time.text().strip()
        end_time = self.yt_end_time.text().strip()
        
        if not start_time or not end_time:
            self.add_log("❌ Please set start and end time", "error")
            return
        
        interval = self.yt_interval.value()
        action = self.yt_action_combo.currentText()
        target = self.yt_target_input.text().strip()
        
        # Check if at least one day is selected
        active_days = [day for day, cb in self.yt_day_checks.items() if cb.isChecked()]
        if not active_days:
            self.add_log("❌ Please select at least one active day", "error")
            return
        
        self.yt_scheduler_running = True
        self.yt_scheduler_paused = False
        
        self.add_log(f"⏰ YT Scheduler started: {start_time}-{end_time}, every {interval}min", "success")
        self.add_log(f"🎬 Action: {action}, Target: {target if target else 'N/A'}", "info")
        self.add_log(f"📅 Active days: {', '.join(active_days)}", "info")
        
        # Update status
        self._update_yt_scheduler_status("Running", start_time)
        
        # Start timer
        from PyQt5.QtCore import QTimer
        self.yt_scheduler_timer = QTimer()
        self.yt_scheduler_timer.timeout.connect(self._yt_scheduler_execute_action)
        self.yt_scheduler_timer.start(interval * 60 * 1000)  # Convert minutes to milliseconds
        
        # Log to scheduler log
        self._add_yt_scheduler_log(f"Scheduler started at {start_time}")
        self._add_yt_scheduler_log(f"Action: {action}, Interval: {interval}min")
    
    def stop_yt_scheduler(self):
        """Stop YouTube Scheduler"""
        self.yt_scheduler_running = False
        self.yt_scheduler_paused = False
        
        if self.yt_scheduler_timer:
            self.yt_scheduler_timer.stop()
        
        self.add_log("⏹️ YT Scheduler stopped", "info")
        self._update_yt_scheduler_status("Stopped", "N/A")
        self._add_yt_scheduler_log("Scheduler stopped")
    
    def pause_yt_scheduler(self):
        """Pause YouTube Scheduler"""
        if not self.yt_scheduler_running:
            self.add_log("❌ Scheduler is not running", "error")
            return
        
        self.yt_scheduler_paused = not self.yt_scheduler_paused
        
        if self.yt_scheduler_paused:
            if self.yt_scheduler_timer:
                self.yt_scheduler_timer.stop()
            self.add_log("⏸️ YT Scheduler paused", "info")
            self._update_yt_scheduler_status("Paused", "N/A")
            self._add_yt_scheduler_log("Scheduler paused")
        else:
            # Resume - restart timer
            interval = self.yt_interval.value()
            if self.yt_scheduler_timer:
                self.yt_scheduler_timer.start(interval * 60 * 1000)
            self.add_log("▶️ YT Scheduler resumed", "info")
            self._update_yt_scheduler_status("Running", self.yt_start_time.text())
            self._add_yt_scheduler_log("Scheduler resumed")
    
    def reset_yt_scheduler(self):
        """Reset YouTube Scheduler"""
        self.stop_yt_scheduler()
        self.yt_scheduler_runs_today = 0
        self.yt_scheduler_last_run = None
        
        self.add_log("🔄 YT Scheduler reset", "info")
        self._update_yt_scheduler_status("Idle", "Not scheduled")
        self._add_yt_scheduler_log("Scheduler reset")
    
    def _yt_scheduler_execute_action(self):
        """Execute scheduled action"""
        if not self.yt_scheduler_running or self.yt_scheduler_paused:
            return
        
        # Check current time
        from datetime import datetime
        now = datetime.now()
        current_time = now.strftime("%H:%M")
        
        start_time = self.yt_start_time.text()
        end_time = self.yt_end_time.text()
        
        if current_time < start_time or current_time > end_time:
            self._add_yt_scheduler_log(f"Outside time range ({current_time}), skipping")
            return
        
        # Check if today is active day
        day_map = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
        today = day_map[now.weekday()]
        
        if not self.yt_day_checks.get(today, QCheckBox()).isChecked():
            self._add_yt_scheduler_log(f"{today} not active, skipping")
            return
        
        # Get action details
        action = self.yt_action_combo.currentText()
        target = self.yt_target_input.text().strip()
        video_url = self.yt_video_url.text().strip()
        comment_text = self.yt_comment_text.toPlainText().strip()
        watch_duration = self.yt_watch_duration.value()
        
        serials = self.target_serials_for_actions()
        if not serials:
            self._add_yt_scheduler_log("No devices — enable Broadcast or check phones in the table")
            self.add_log("❌ Scheduler: no target devices", "error")
            return
        
        self.add_log(f"🎬 Executing: {action}", "success")
        self._add_yt_scheduler_log(f"[{current_time}] Executing: {action}")
        
        # Execute action based on selection
        import threading
        
        def execute_device(serial):
            try:
                if "Watch" in action:
                    self._scheduler_watch_video(serial, target, video_url, watch_duration)
                elif "Like" in action:
                    self._scheduler_like_video(serial, target, video_url)
                elif "Subscribe" in action:
                    self._scheduler_subscribe(serial, target)
                elif "Comment" in action:
                    self._scheduler_comment(serial, target, video_url, comment_text)
                elif "Search" in action:
                    self._scheduler_search(serial, target)
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=execute_device, args=(serial,))
            thread.start()
        
        # Update stats
        self.yt_scheduler_runs_today += 1
        self.yt_scheduler_last_run = current_time
        self._update_yt_scheduler_status("Running", self._get_next_run_time())
    
    def _scheduler_watch_video(self, serial, target, video_url, duration):
        """Watch video action"""
        import random
        import time
        
        if video_url:
            # Open specific video
            adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", video_url)
        else:
            # Search and watch
            adb.run_adb(serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1")
            time.sleep(random.uniform(3, 5))
            adb.run_adb(serial, "shell", "input", "tap", "950", "130")
            time.sleep(random.uniform(1, 2))
            if target:
                adb.run_adb(serial, "shell", "input", "text", target.replace(" ", "%s"))
                time.sleep(random.uniform(1, 2))
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                time.sleep(random.uniform(3, 5))
                adb.run_adb(serial, "shell", "input", "tap", str(540 + random.randint(-20, 20)), str(350 + random.randint(-10, 10)))
        
        # Watch for duration
        time.sleep(duration)
        self.add_log(f"✅ {serial}: Watched video", "success")
    
    def _scheduler_like_video(self, serial, target, video_url):
        """Like video action"""
        import random
        import time
        
        time.sleep(random.uniform(5, 10))
        adb.run_adb(serial, "shell", "input", "tap", str(220 + random.randint(-8, 8)), str(1620 + random.randint(-8, 8)))
        self.add_log(f"✅ {serial}: Liked video", "success")
    
    def _scheduler_subscribe(self, serial, target):
        """Subscribe action"""
        import random
        import time
        
        time.sleep(random.uniform(5, 10))
        adb.run_adb(serial, "shell", "input", "tap", str(800 + random.randint(-10, 10)), str(1850 + random.randint(-10, 10)))
        self.add_log(f"✅ {serial}: Subscribed", "success")
    
    def _scheduler_comment(self, serial, target, video_url, comment_text):
        """Comment action"""
        import random
        import time
        
        if not comment_text:
            self.add_log(f"❌ {serial}: No comment text provided", "error")
            return
        
        time.sleep(random.uniform(8, 15))
        # Scroll to comments
        adb.run_adb(serial, "shell", "input", "swipe", "540", "1500", "540", "600")
        time.sleep(random.uniform(2, 3))
        
        # Click comment box
        adb.run_adb(serial, "shell", "input", "tap", "300", "1700")
        time.sleep(random.uniform(1, 2))
        
        # Type comment
        adb.run_adb(serial, "shell", "input", "text", comment_text.replace(" ", "%s"))
        time.sleep(random.uniform(1, 2))
        
        # Send
        adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
        self.add_log(f"✅ {serial}: Commented", "success")
    
    def _scheduler_search(self, serial, target):
        """Search action"""
        import random
        import time
        
        if not target:
            self.add_log(f"❌ {serial}: No search target", "error")
            return
        
        time.sleep(random.uniform(3, 5))
        adb.run_adb(serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(random.uniform(3, 5))
        adb.run_adb(serial, "shell", "input", "tap", "950", "130")
        time.sleep(random.uniform(1, 2))
        adb.run_adb(serial, "shell", "input", "text", target.replace(" ", "%s"))
        time.sleep(random.uniform(1, 2))
        adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
        self.add_log(f"✅ {serial}: Searched '{target}'", "success")
    
    def _update_yt_scheduler_status(self, status, next_run):
        """Update scheduler status display"""
        self.yt_scheduler_status.setText(
            f"Status: {status}\n"
            f"Next Run: {next_run}\n"
            f"Total Runs Today: {self.yt_scheduler_runs_today}\n"
            f"Last Run: {self.yt_scheduler_last_run or 'Never'}"
        )
    
    def _get_next_run_time(self):
        """Calculate next run time"""
        from datetime import datetime, timedelta
        now = datetime.now()
        interval = self.yt_interval.value()
        next_run = now + timedelta(minutes=interval)
        return next_run.strftime("%H:%M")
    
    def _add_yt_scheduler_log(self, message):
        """Add message to scheduler log"""
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        current = self.yt_scheduler_log.toPlainText()
        new_entry = f"[{timestamp}] {message}"
        
        if current and current != "Scheduler execution log will appear here...":
            self.yt_scheduler_log.setText(f"{current}\n{new_entry}")
        else:
            self.yt_scheduler_log.setText(new_entry)
    
    # ==================== ADSENSE SCHEDULER ACTIONS ====================
    
    def start_adsense_scheduler(self):
        """Start AdSense Scheduler"""
        if not self.adsense_scheduler_enable.isChecked():
            self.add_log("❌ Please enable scheduler first", "error")
            return
        
        # Validate inputs
        start_time = self.adsense_start_time.text().strip()
        end_time = self.adsense_end_time.text().strip()
        
        if not start_time or not end_time:
            self.add_log("❌ Please set start and end time", "error")
            return
        
        # Check if websites are added
        if not self.adsense_websites:
            self.add_log("❌ Please add websites in AdSense Tab first", "error")
            return
        
        interval = self.adsense_interval.value()
        session_duration = self.adsense_session_duration.value()
        
        # Check if at least one day is selected
        active_days = [day for day, cb in self.adsense_day_checks.items() if cb.isChecked()]
        if not active_days:
            self.add_log("❌ Please select at least one active day", "error")
            return
        
        self.adsense_scheduler_running = True
        self.adsense_scheduler_paused = False
        
        self.add_log(f"⏰ AdSense Scheduler started: {start_time}-{end_time}, every {interval}min", "success")
        self.add_log(f"⏱️ Session duration: {session_duration}min", "info")
        self.add_log(f"📅 Active days: {', '.join(active_days)}", "info")
        
        # Update status
        self._update_adsense_scheduler_status("Running", start_time)
        
        # Start timer
        from PyQt5.QtCore import QTimer
        self.adsense_scheduler_timer = QTimer()
        self.adsense_scheduler_timer.timeout.connect(self._adsense_scheduler_execute_session)
        self.adsense_scheduler_timer.start(interval * 60 * 1000)  # Convert minutes to milliseconds
        
        # Log to scheduler log
        self._add_adsense_scheduler_log(f"Scheduler started at {start_time}")
        self._add_adsense_scheduler_log(f"Interval: {interval}min, Session: {session_duration}min")
    
    def stop_adsense_scheduler(self):
        """Stop AdSense Scheduler"""
        self.adsense_scheduler_running = False
        self.adsense_scheduler_paused = False
        
        if hasattr(self, 'adsense_scheduler_timer') and self.adsense_scheduler_timer:
            self.adsense_scheduler_timer.stop()
        
        self.add_log("⏹️ AdSense Scheduler stopped", "info")
        self._update_adsense_scheduler_status("Stopped", "N/A")
        self._add_adsense_scheduler_log("Scheduler stopped")
    
    def pause_adsense_scheduler(self):
        """Pause AdSense Scheduler"""
        if not hasattr(self, 'adsense_scheduler_running') or not self.adsense_scheduler_running:
            self.add_log("❌ Scheduler is not running", "error")
            return
        
        self.adsense_scheduler_paused = not self.adsense_scheduler_paused
        
        if self.adsense_scheduler_paused:
            if hasattr(self, 'adsense_scheduler_timer') and self.adsense_scheduler_timer:
                self.adsense_scheduler_timer.stop()
            self.add_log("⏸️ AdSense Scheduler paused", "info")
            self._update_adsense_scheduler_status("Paused", "N/A")
            self._add_adsense_scheduler_log("Scheduler paused")
        else:
            # Resume - restart timer
            interval = self.adsense_interval.value()
            if hasattr(self, 'adsense_scheduler_timer') and self.adsense_scheduler_timer:
                self.adsense_scheduler_timer.start(interval * 60 * 1000)
            self.add_log("▶️ AdSense Scheduler resumed", "info")
            self._update_adsense_scheduler_status("Running", self.adsense_start_time.text())
            self._add_adsense_scheduler_log("Scheduler resumed")
    
    def reset_adsense_scheduler(self):
        """Reset AdSense Scheduler"""
        self.stop_adsense_scheduler()
        self.adsense_scheduler_runs_today = 0
        self.adsense_scheduler_last_run = None
        
        self.add_log("🔄 AdSense Scheduler reset", "info")
        self._update_adsense_scheduler_status("Idle", "Not scheduled")
        self._add_adsense_scheduler_log("Scheduler reset")
    
    def _adsense_scheduler_execute_session(self):
        """Execute scheduled AdSense session"""
        if not self.adsense_scheduler_running or self.adsense_scheduler_paused:
            return
        
        # Check current time
        from datetime import datetime
        now = datetime.now()
        current_time = now.strftime("%H:%M")
        
        start_time = self.adsense_start_time.text()
        end_time = self.adsense_end_time.text()
        
        if current_time < start_time or current_time > end_time:
            self._add_adsense_scheduler_log(f"Outside time range ({current_time}), skipping")
            return
        
        # Check if today is active day
        day_map = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
        today = day_map[now.weekday()]
        
        if not self.adsense_day_checks.get(today, QCheckBox()).isChecked():
            self._add_adsense_scheduler_log(f"{today} not active, skipping")
            return
        
        # Get session details
        session_duration = self.adsense_session_duration.value()  # in minutes
        random_website = self.adsense_random_website.isChecked()
        
        serials = self.target_serials_for_actions()
        if not serials:
            self._add_adsense_scheduler_log("No devices — enable Broadcast or check phones in the table")
            self.add_log("❌ AdSense scheduler: no target devices", "error")
            return
        if not self.adsense_websites:
            self._add_adsense_scheduler_log("No websites in list — add URLs in AdSense tab")
            self.add_log("❌ AdSense scheduler: no websites configured", "error")
            return
        
        self.add_log(f"💰 Starting AdSense session ({session_duration}min)", "success")
        self._add_adsense_scheduler_log(f"[{current_time}] Starting session")
        
        # Execute session
        import threading
        import random
        import time
        
        def session_device(serial):
            try:
                # Select website
                if random_website:
                    website = random.choice(self.adsense_websites)
                else:
                    website = self.adsense_websites[0]
                
                # Convert minutes to seconds
                session_seconds = session_duration * 60
                
                # Open browser with website
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", website)
                time.sleep(random.uniform(3, 5))
                
                # Browse for session duration with human-like scrolling
                elapsed = 0
                scroll_count = 0
                while elapsed < session_seconds:
                    # Random scrolling
                    if elapsed % random.randint(30, 60) == 0:
                        scroll_direction = random.choice(["up", "down"])
                        x = 540 + random.randint(-50, 50)
                        
                        if scroll_direction == "down":
                            y_start = 600 + random.randint(-50, 50)
                            y_end = 1400 + random.randint(-50, 50)
                        else:
                            y_start = 1400 + random.randint(-50, 50)
                            y_end = 600 + random.randint(-50, 50)
                        
                        adb.run_adb(serial, "shell", "input", "swipe",
                                   str(x), str(y_start), str(x), str(y_end))
                        scroll_count += 1
                    
                    time.sleep(10)
                    elapsed += 10
                
                self.add_log(f"✅ {serial}: Session complete ({scroll_count} scrolls)", "success")
                
            except Exception as e:
                self.add_log(f"❌ {serial}: {str(e)}", "error")
        
        for serial in serials:
            thread = threading.Thread(target=session_device, args=(serial,))
            thread.start()
        
        # Update stats
        self.adsense_scheduler_runs_today += 1
        self.adsense_scheduler_last_run = current_time
        self._update_adsense_scheduler_status("Running", self._get_adsense_next_run_time())
        self._add_adsense_scheduler_log(f"Session complete, next run at {self._get_adsense_next_run_time()}")
    
    def _update_adsense_scheduler_status(self, status, next_run):
        """Update AdSense scheduler status display"""
        self.adsense_scheduler_status.setText(
            f"Status: {status}\n"
            f"Next Run: {next_run}\n"
            f"Total Sessions Today: {self.adsense_scheduler_runs_today}\n"
            f"Last Run: {self.adsense_scheduler_last_run or 'Never'}"
        )
    
    def _get_adsense_next_run_time(self):
        """Calculate next run time"""
        from datetime import datetime, timedelta
        now = datetime.now()
        interval = self.adsense_interval.value()
        next_run = now + timedelta(minutes=interval)
        return next_run.strftime("%H:%M")
    
    def _add_adsense_scheduler_log(self, message):
        """Add message to AdSense scheduler log"""
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        current = self.adsense_scheduler_log.toPlainText()
        new_entry = f"[{timestamp}] {message}"
        
        if current and current != "Scheduler execution log will appear here...":
            self.adsense_scheduler_log.setText(f"{current}\n{new_entry}")
        else:
            self.adsense_scheduler_log.setText(new_entry)
    
    # ==================== HELPER METHODS ====================
    
    def toggle_dark_mode(self):
        """Toggle dark/light mode"""
        self.dark_mode = not self.dark_mode
        
        if self.dark_mode:
            self.dark_mode_btn.setText("☀️ Light Mode")
            self.apply_dark_theme()
            self.add_log("🌙 Dark mode enabled", "info")
        else:
            self.dark_mode_btn.setText("🌙 Dark Mode")
            self.apply_light_theme()
            self.add_log("☀️ Light mode enabled", "info")
    
    def apply_dark_theme(self):
        """Apply dark theme to entire application"""
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #1e1e1e;
                color: #e0e0e0;
            }
            QGroupBox {
                background-color: #2d2d2d;
                border: 2px solid #3d3d3d;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QLabel {
                color: #e0e0e0;
            }
            QLineEdit, QTextEdit, QComboBox, QSpinBox {
                background-color: #2d2d2d;
                color: #e0e0e0;
                border: 2px solid #3d3d3d;
                border-radius: 5px;
                padding: 5px;
            }
            QTableWidget {
                background-color: #2d2d2d;
                color: #e0e0e0;
                gridline-color: #3d3d3d;
            }
            QTableWidget::item:selected {
                background-color: #0d47a1;
            }
            QHeaderView::section {
                background-color: #0d47a1;
                color: white;
                padding: 8px;
                border: 1px solid #1565c0;
            }
            QScrollArea {
                background-color: #1e1e1e;
                border: none;
            }
            QListWidget {
                background-color: #2d2d2d;
                color: #e0e0e0;
            }
            QListWidget::item:selected {
                background-color: #0d47a1;
            }
            QCheckBox {
                color: #e0e0e0;
            }
            QTabBar::tab {
                background-color: #2d2d2d;
                color: #e0e0e0;
            }
        """)
    
    def apply_light_theme(self):
        """Apply light theme to entire application"""
        self.setStyleSheet("")  # Remove dark theme stylesheet
    
    def toggle_wifi_mode(self):
        """Toggle WiFi mode for wireless connections"""
        self.wifi_mode = not self.wifi_mode
        
        if self.wifi_mode:
            self.wifi_mode_btn.setText("📶 WiFi Mode: ON")
            self.wifi_mode_btn.setStyleSheet("""
                QPushButton {
                    background: #4CAF50;
                    color: white;
                    padding: 8px 20px;
                    border-radius: 4px;
                    font-weight: bold;
                }
            """)
            self.add_log("📶 WiFi Mode enabled - Devices will stay connected wirelessly", "success")
            # Enable TCP/IP on all connected devices
            serials = self.get_all_serials()
            for serial in serials:
                try:
                    adb.run_adb(serial, "tcpip", "5555")
                    self.add_log(f"✅ {serial}: TCP/IP enabled on port 5555", "success")
                except Exception as e:
                    self.add_log(f"❌ {serial}: {str(e)}", "error")
        else:
            self.wifi_mode_btn.setText("📶 WiFi Mode: OFF")
            self.wifi_mode_btn.setStyleSheet("""
                QPushButton {
                    background: #FF9800;
                    color: white;
                    padding: 8px 20px;
                    border-radius: 4px;
                    font-weight: bold;
                }
            """)
            self.add_log("📶 WiFi Mode disabled", "info")
    
    def select_all_devices(self):
        """Select all devices in table"""
        for row in range(self.device_table.rowCount()):
            checkbox_item = self.device_table.item(row, 0)
            if checkbox_item:
                checkbox_item.setCheckState(Qt.Checked)
        
        count = self.device_table.rowCount()
        self.selected_count_label.setText(f"Selected: {count}")
        self.add_log(f"✅ Selected all {count} devices", "info")
    
    def deselect_all_devices(self):
        """Deselect all devices in table"""
        for row in range(self.device_table.rowCount()):
            checkbox_item = self.device_table.item(row, 0)
            if checkbox_item:
                checkbox_item.setCheckState(Qt.Unchecked)
        
        self.selected_count_label.setText("Selected: 0")
        self.add_log("❌ Deselected all devices", "info")
    
    def on_device_cell_clicked(self, row, column):
        """Handle cell click in device table"""
        # If checkbox column clicked, toggle checkbox
        if column == 0:
            item = self.device_table.item(row, 0)
            if item:
                if item.checkState() == Qt.Checked:
                    item.setCheckState(Qt.Unchecked)
                else:
                    item.setCheckState(Qt.Checked)
                
                # Update selected count
                selected = sum(1 for r in range(self.device_table.rowCount()) 
                             if self.device_table.item(r, 0) and self.device_table.item(r, 0).checkState() == Qt.Checked)
                self.selected_count_label.setText(f"Selected: {selected}")
        else:
            # Select the row
            self.device_table.selectRow(row)
    
    def get_selected_serials(self) -> list:
        """Serials of rows with checkbox checked only (may be empty)."""
        selected = []
        for row in range(self.device_table.rowCount()):
            checkbox_item = self.device_table.item(row, 0)
            if checkbox_item and checkbox_item.checkState() == Qt.Checked:
                serial_item = self.device_table.item(row, 2)
                if serial_item:
                    selected.append(serial_item.text())
        return selected

    def target_serials_for_actions(self) -> list:
        """Broadcast ON → all connected devices; OFF → only checked rows (can be empty)."""
        if self.broadcast_mode:
            return list(self.get_all_serials() or [])
        return self.get_selected_serials()
    
    def update_battery_info(self, serial: str, row: int):
        """Update battery information for device"""
        try:
            result = adb.run_adb(serial, "shell", "dumpsys", "battery")
            if result:
                # Parse battery level
                for line in result.split('\n'):
                    if 'level' in line:
                        try:
                            level = int(line.split(':')[1].strip())
                            is_charging = 'status: 2' in result or 'status: 5' in result
                            self.battery_ui_signal.emit(row, level, is_charging)
                        except:
                            pass
        except Exception as e:
            pass  # Silently fail

    def _apply_battery_ui_update(self, row: int, level: int, is_charging: bool):
        """Apply battery changes on UI thread only."""
        if row < 0 or row >= self.device_table.rowCount():
            return
        charging_item = self.device_table.item(row, 3)
        if not charging_item:
            return
        icon = "⚡" if is_charging else "🔋"
        charging_item.setText(f"{icon} {level}%")
        if level > 50:
            charging_item.setForeground(Qt.green)
        elif level > 20:
            charging_item.setForeground(Qt.darkYellow)
        else:
            charging_item.setForeground(Qt.red)
    
    def get_all_serials(self) -> list:
        """Get all connected device serials"""
        return [d.get("serial") for d in self.connected_devices]
    
    def execute_action(self, serial: str, action: str):
        """Device table quick actions: real taps via YouTubeMobileBot (same coords as YT tab)."""
        from PyQt5.QtWidgets import QInputDialog

        self.add_log(f"▶ {action} on {serial}...", "info")

        def run_bot(comment_text: str | None = None):
            try:
                if action == "Like":
                    self.youtube_bot.like_video([serial])
                elif action == "Dis":
                    self.youtube_bot.dislike_video([serial])
                elif action == "Sub":
                    self.youtube_bot.subscribe([serial])
                elif action == "Cmt":
                    if not comment_text or not comment_text.strip():
                        self.add_log("❌ Comment empty", "error")
                        return
                    self.youtube_bot.comment_on_video([serial], comment_text.strip())
                else:
                    self.add_log(f"❌ Unknown action: {action}", "error")
                    return
                self.add_log(f"✅ {action} sent on {serial}", "success")
            except Exception as e:
                self.add_log(f"❌ {serial}: {e}", "error")

        if action == "Cmt":
            text, ok = QInputDialog.getText(self, "Comment", "Comment text for this phone:")
            if not ok:
                return
            threading.Thread(target=run_bot, args=(text,), daemon=True).start()
        else:
            threading.Thread(target=run_bot, args=(None,), daemon=True).start()
    
    def execute_adb_command(self, serials: list, command: str, action_name: str):
        """Run raw `adb shell` text on each device via PhoneWorker (`shell:` prefix in phone_worker.py)."""
        if not serials:
            self.add_log("❌ No devices selected", "error")
            return
        
        self.add_log(f"Broadcasting: {action_name} to {len(serials)} devices", "info")
        # Must use shell:<cmd> — passing only action_name made u2 run shell("Home") etc.
        shell_wrapped = f"shell:{command}" if not str(command).startswith("shell:") else command
        for serial in serials:
            self.phone_manager.add_command(serial, shell_wrapped)
    
    def execute_search(self):
        """Quick Controls: copy keyword to YouTube tab and run search + watch."""
        keyword = self.keyword_input.text().strip()
        if not keyword:
            self.add_log("❌ Enter keyword in Quick Controls", "error")
            return
        self.add_log(f"🔍 Searching: {keyword}", "info")
        if hasattr(self, "yt_keyword_input"):
            self.yt_keyword_input.setText(keyword)
        self.yt_search_and_watch()
    
    def visit_url_in_browser(self):
        """Quick Controls: same as Browser tab 'Visit Custom URL' using top URL field."""
        url = self.url_input.text().strip()
        if not url:
            self.add_log("❌ Enter URL in Quick Controls", "error")
            return
        if hasattr(self, "browser_url_input"):
            self.browser_url_input.setText(url)
        self.browser_visit_custom_url()
    
    def execute_visit(self):
        """Quick Controls: open URL (Browser tab flow)."""
        url = self.url_input.text().strip()
        if url:
            self.add_log(f"🌐 Visiting: {url}", "info")
            self.visit_url_in_browser()

    def toggle_voice_control(self):
        """Toggle Jarvis voice listener."""
        is_enabled = self.voice_toggle_btn.isChecked()
        if is_enabled:
            self.start_voice_control()
        else:
            self.stop_voice_control()

    def start_voice_control(self):
        """Start background voice listener."""
        if self.voice_worker and self.voice_worker.isRunning():
            return
        if sr is None:
            self.add_log("❌ Install SpeechRecognition to use Jarvis voice control", "error")
            self.voice_toggle_btn.setChecked(False)
            self.voice_toggle_btn.setText("🎙 Jarvis: OFF")
            return
        self.voice_worker = VoiceCommandWorker(wake_word="jarvis")
        self.voice_worker.command_detected.connect(self.on_voice_command_detected)
        self.voice_worker.status_update.connect(self.add_log)
        self.voice_worker.start()
        self.voice_toggle_btn.setText("🎙 Jarvis: ON")
        self.add_log("🎤 Voice command enabled. Say: 'Jarvis <command>'", "success")
        self.add_log("ℹ️ Debug ON: raw mic phrases will appear as 'Heard raw'", "info")

    def stop_voice_control(self):
        """Stop background voice listener."""
        if self.voice_worker:
            self.voice_worker.stop()
            self.voice_worker.wait(1500)
            self.voice_worker = None
        if hasattr(self, "voice_toggle_btn"):
            self.voice_toggle_btn.setChecked(False)
            self.voice_toggle_btn.setText("🎙 Jarvis: OFF")
        self.add_log("🎤 Voice command disabled", "info")

    def on_voice_command_detected(self, command_text: str):
        """Handle parsed voice command in UI thread."""
        if not command_text:
            return
        self.add_log(f"🗣 Voice command: {command_text}", "info")
        self.execute_voice_command(command_text)

    def _normalize_voice_command(self, command_text: str) -> str:
        cleaned = command_text.lower().strip()
        cleaned = re.sub(r"[^a-z0-9 ]+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned

    def _contains_any(self, text: str, words) -> bool:
        return any(w in text for w in words)

    def _phrase_in(self, text: str, phrases) -> bool:
        return any(p in text for p in phrases)

    def speak_feedback(self, text: str):
        """Speak command feedback asynchronously."""
        if not text:
            return

        def _speak():
            try:
                # Windows native TTS fallback (no extra dependency needed).
                safe = text.replace("'", "''")
                ps_cmd = (
                    "Add-Type -AssemblyName System.Speech; "
                    "$speak = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    "$speak.Rate = -2; "
                    "$speak.Volume = 100; "
                    "try { $speak.SelectVoice('Microsoft Zira Desktop') } catch {} ; "
                    f"$speak.Speak('{safe}');"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=8,
                )
            except Exception:
                # Keep silent on TTS errors; command execution should not fail.
                pass

        threading.Thread(target=_speak, daemon=True).start()

    def execute_voice_command(self, command_text: str):
        """Map Jarvis command text to existing app actions."""
        cmd = self._normalize_voice_command(command_text)
        if not cmd:
            self.add_log("⚠️ Empty voice command", "error")
            return

        words = set(cmd.split())
        has_wifi_word = ("wifi" in words) or ("wi fi" in cmd)
        has_connect_intent = self._contains_any(cmd, ["connect", "jodo", "jod do", "join"])
        has_disconnect_intent = self._contains_any(cmd, ["disconnect", "stop", "off", "hatao", "remove"])

        device_words = ["device", "phone", "phones", "mobile", "mobail", "mobaile", "screen", "fon"]
        lock_words = ["lock", "lok", "lakh", "band", "close"]
        unlock_words = ["unlock", "ulock", "anlok", "open", "khol", "kholo", "wake", "start"]

        is_unlock_cmd = (
            self._contains_any(cmd, unlock_words)
            and self._contains_any(cmd, device_words)
        ) or self._phrase_in(
            cmd,
            [
                "phone unlock",
                "mobile unlock",
                "unlock phone",
                "unlock mobile",
                "phone kholo",
                "mobile kholo",
                "phone ko kholo",
                "mobile ko kholo",
                "screen kholo",
                "wake phone",
            ],
        )

        is_lock_cmd = (
            self._contains_any(cmd, lock_words)
            and self._contains_any(cmd, device_words)
        ) or self._phrase_in(
            cmd,
            [
                "phone lock",
                "mobile lock",
                "lock phone",
                "lock mobile",
                "phone ko band",
                "mobile ko band",
                "screen band",
                "phone band",
                "mobile band",
            ],
        )

        # Single-word fallback commands (very common in noisy speech input).
        if cmd in {"unlock", "ulock", "anlok", "wake", "unlock phone", "phone unlock", "mobile unlock"}:
            is_unlock_cmd = True
        if cmd in {"lock", "lok", "lock phone", "phone lock", "mobile lock"}:
            is_lock_cmd = True

        # Guard against "unlock" being misread as "lock" due to substring overlap.
        if is_unlock_cmd:
            is_lock_cmd = False

        # Device controls (robust matching for misheard phrases)
        if self._contains_any(cmd, ["scan", "scen", "skin"]) and self._contains_any(cmd, ["device", "phone", "phones", "mobile"]):
            self.scan_devices()
            self.speak_feedback("Done boss. Devices scan start ho gaya.")
            return
        if has_wifi_word and has_disconnect_intent:
            self.disconnect_wifi_all()
            self.speak_feedback("Done boss. WiFi ADB disconnect command run ho gaya.")
            return
        if has_wifi_word and has_connect_intent:
            self.connect_wifi_all()
            self.speak_feedback("Done boss. WiFi connect command run ho gaya.")
            return
        if is_unlock_cmd:
            self.wake_screen()
            self.speak_feedback("Done boss. Phone unlock ho gaya.")
            return
        if is_lock_cmd:
            self.lock_screen()
            self.speak_feedback("Done boss. Phone lock ho gaya.")
            return

        # Quick controls
        if self._contains_any(cmd, ["search", "serch", "find"]) and self._contains_any(cmd, ["youtube", "video", "yt"]):
            self.execute_search()
            self.speak_feedback("Done boss. YouTube search command run ho gaya.")
            return
        if self._contains_any(cmd, ["visit", "open url", "open website", "browser"]):
            self.execute_visit()
            self.speak_feedback("Done boss. Website visit command run ho gaya.")
            return

        # Scheduler controls
        if "start" in cmd and "youtube" in cmd and "scheduler" in cmd:
            self.start_yt_scheduler()
            self.speak_feedback("Done boss. YouTube scheduler start ho gaya.")
            return
        if "stop" in cmd and "youtube" in cmd and "scheduler" in cmd:
            self.stop_yt_scheduler()
            self.speak_feedback("Done boss. YouTube scheduler stop ho gaya.")
            return
        if "start" in cmd and "adsense" in cmd and "scheduler" in cmd:
            self.start_adsense_scheduler()
            self.speak_feedback("Done boss. AdSense scheduler start ho gaya.")
            return
        if "stop" in cmd and "adsense" in cmd and "scheduler" in cmd:
            self.stop_adsense_scheduler()
            self.speak_feedback("Done boss. AdSense scheduler stop ho gaya.")
            return

        self.add_log(f"⚠️ Unknown Jarvis command: {command_text}", "error")
        self.speak_feedback("Sorry boss. Command samajh nahi aaya.")

    def test_mic_once(self):
        """One-shot mic test to quickly verify speech capture."""
        if sr is None:
            self.add_log("❌ SpeechRecognition missing. Install dependencies first.", "error")
            return

        def _run_test():
            recognizer = sr.Recognizer()
            recognizer.energy_threshold = 220
            recognizer.dynamic_energy_threshold = True
            try:
                self._log_threadsafe("🧪 Mic test: बोलो ab (3 sec window)...", "info")
                with sr.Microphone() as source:
                    try:
                        recognizer.adjust_for_ambient_noise(source, duration=0.4)
                    except Exception:
                        pass
                    audio = recognizer.listen(source, timeout=4, phrase_time_limit=3)
                try:
                    heard = recognizer.recognize_google(audio).strip().lower()
                    if heard:
                        self._log_threadsafe(f"✅ Mic test heard: {heard}", "success")
                    else:
                        self._log_threadsafe("⚠️ Mic test captured audio but no text", "error")
                except sr.UnknownValueError:
                    self._log_threadsafe("❌ Mic test: audio mila but speech samajh nahi aayi", "error")
                except sr.RequestError:
                    self._log_threadsafe("❌ Mic test: Google speech API unavailable/internet issue", "error")
                except Exception as e:
                    self._log_threadsafe(f"❌ Mic test failed: {e}", "error")
            except sr.WaitTimeoutError:
                self._log_threadsafe("❌ Mic test timeout: kuch bola nahi detect hua", "error")
            except Exception as e:
                self._log_threadsafe(f"❌ Mic init/access error: {e}", "error")

        threading.Thread(target=_run_test, daemon=True).start()

    def closeEvent(self, event):
        """Ensure background listeners/workers are stopped cleanly."""
        try:
            self.stop_voice_control()
        except Exception:
            pass
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    
    # Set application font
    font = QFont("Arial", 10)
    app.setFont(font)
    
    window = MMBMobileBotWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

