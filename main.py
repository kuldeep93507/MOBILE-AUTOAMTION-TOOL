"""
MMB Jarvis - GOD MODE
Main GUI Application with All Features

UI Structure (from screenshot):
- Red header bar
- Device connection panel
- Device table with action cells
- Right control panel (Nav, System, YouTube, etc.)
- Bottom activity log
- Bottom tabs (Phones, App Manager, Screen View, etc.)
- NEW: Jarvis Tab with voice control

Author: MMB Jarvis Team
Version: 4.0 (God Mode)
"""

import sys
import os
import asyncio
import shutil

# Windows: make stdout UTF-8 when supported (helps emoji in logs)
if sys.platform == "win32":
    os.environ.setdefault("PYTHONUTF8", "1")
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
from datetime import datetime
from typing import List, Dict

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QCheckBox,
    QTextEdit, QTabWidget, QGroupBox, QLineEdit, QSpinBox, QComboBox,
    QHeaderView, QMessageBox, QProgressBar, QFrame, QScrollArea, QSplitter, QInputDialog,
    QStackedWidget
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QSize, QProcess
from PyQt5.QtGui import QFont, QColor, QIcon, QPalette, QPixmap

# Import modules
from jarvis_engine import JarvisEngine, JarvisConfig
from human_behavior import HumanConfig
from youtube_automation import YouTubeAutomation, YouTubeConfig
from proxy_manager import ProxyManager, ProxyConfig
from website_bot import WebsiteBot, WebsiteBotConfig
from voice_control import JarvisVoice, VoiceConfig
from ai_brain import JarvisAIBrain, AIConfig
import adb_controller as adb


# ============================================================
# Custom QThread for Async Tasks
# ============================================================

class AsyncWorker(QThread):
    """Run async functions in background thread"""
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(str)
    
    def __init__(self, coro_func, *args, **kwargs):
        super().__init__()
        self.coro_func = coro_func
        self.args = args
        self.kwargs = kwargs
    
    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self.coro_func(*self.args, **self.kwargs))
            loop.close()
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


# ============================================================
# Main Window
# ============================================================

class MMBJarvisWindow(QMainWindow):
    """
    Main application window
    """
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MMB Jarvis - GOD MODE | Immortal Multi-Device Automation")
        self.setGeometry(100, 100, 1600, 1000)
        
        # Initialize Jarvis engine
        self.jarvis_engine = None
        self.is_running = False
        self.devices_cache: list[dict] = []
        self.simple_schedule_timer = None
        self.scrcpy_processes: dict[str, QProcess] = {}
        
        # Setup UI
        self._setup_ui()
        
        # Start timers
        self._setup_timers()
        
        print("✅ MMB Jarvis GUI initialized")
    
    def _setup_ui(self):
        """Setup complete UI"""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(5, 5, 5, 5)
        main_layout.setSpacing(5)
        
        # Top header
        header = self._create_header()
        main_layout.addWidget(header)
        
        # Connection panel
        conn_panel = self._create_connection_panel()
        main_layout.addWidget(conn_panel)
        
        # Control bar
        control_bar = self._create_control_bar()
        main_layout.addWidget(control_bar)
        
        # Main content area (splitter for resizable panels)
        from PyQt5.QtWidgets import QSplitter
        splitter = QSplitter(Qt.Horizontal)
        
        # Left: Device table
        device_table_widget = self._create_device_table()
        splitter.addWidget(device_table_widget)
        
        # Right: Control panel
        control_panel_widget = self._create_control_panel()
        splitter.addWidget(control_panel_widget)
        
        # Set initial sizes (40% left, 60% right)
        splitter.setSizes([500, 700])
        
        main_layout.addWidget(splitter, 1)
        
        # Activity log
        log_panel = self._create_activity_log()
        main_layout.addWidget(log_panel)
        
        # Bottom tabs (ONLY tab widget, no overlap)
        self.bottom_tabs = QTabWidget()
        self._setup_bottom_tabs()
        main_layout.addWidget(self.bottom_tabs)
        
        # Status bar
        self.statusBar().showMessage("✅ Ready - Click row to control phone")
        self.statusBar().setStyleSheet("QStatusBar { background: #2d572c; color: white; font-size: 11px; }")
    
    def _create_header(self) -> QLabel:
        """Create red header bar"""
        header = QLabel(" MMB Jarvis - GOD MODE | Full Android Control + YouTube Automation (100+ Phones)")
        header.setFont(QFont("Arial", 14, QFont.Bold))
        header.setStyleSheet("""
            QLabel {
                background: #b71c1c;
                color: white;
                padding: 12px;
                border-radius: 0px;
            }
        """)
        header.setAlignment(Qt.AlignCenter)
        return header
    
    def _create_connection_panel(self) -> QGroupBox:
        """Create connection panel"""
        group = QGroupBox("Connection")
        layout = QHBoxLayout(group)
        
        # Phone IPs text area
        ip_label = QLabel("Phone IPs:")
        ip_label.setFont(QFont("Arial", 10, QFont.Bold))
        self.ip_text = QTextEdit()
        self.ip_text.setMaximumHeight(60)
        self.ip_text.setPlaceholderText("192.168.1.44:5555\n192.168.1.41:5555")
        
        layout.addWidget(ip_label, 0)
        layout.addWidget(self.ip_text, 1)
        
        # Buttons
        btn_layout = QVBoxLayout()
        
        btn_connect = QPushButton("⬆️ Connect All")
        btn_connect.setStyleSheet("background: #1976D2; color: white; font-weight: bold;")
        btn_connect.clicked.connect(self.connect_all_devices)
        btn_layout.addWidget(btn_connect)
        
        btn_scan = QPushButton("🔍 Scan / Refresh")
        btn_scan.setStyleSheet("background: #388E3C; color: white; font-weight: bold;")
        btn_scan.clicked.connect(self.scan_devices)
        btn_layout.addWidget(btn_scan)
        
        btn_pair = QPushButton("🔗 Pair New Phone")
        btn_pair.setStyleSheet("background: #F57C00; color: white; font-weight: bold;")
        btn_pair.clicked.connect(self.pair_new_phone)
        btn_layout.addWidget(btn_pair)
        
        btn_restart = QPushButton("🔄 Restart ADB")
        btn_restart.setStyleSheet("background: #757575; color: white;")
        btn_restart.clicked.connect(self.restart_adb)
        btn_layout.addWidget(btn_restart)

        btn_reload = QPushButton("♻️ Reload Tool")
        btn_reload.setStyleSheet("background: #455A64; color: white; font-weight: bold;")
        btn_reload.clicked.connect(self.reload_tool)
        btn_layout.addWidget(btn_reload)
        
        btn_wifi = QPushButton("📶 Enable WiFi ADB")
        btn_wifi.setStyleSheet("background: #7B1FA2; color: white;")
        btn_wifi.clicked.connect(self.enable_wifi_adb)
        btn_layout.addWidget(btn_wifi)
        
        layout.addLayout(btn_layout)
        
        # Android indicator
        android_label = QLabel("Android 10\nUSB-WiFi:")
        android_label.setAlignment(Qt.AlignCenter)
        android_label.setFont(QFont("Arial", 9))
        layout.addWidget(android_label)
        
        return group
    
    def _create_control_bar(self) -> QWidget:
        """Create control bar with keyword and URL inputs"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Keyword input
        keyword_label = QLabel("Keyword:")
        self.keyword_input = QLineEdit()
        self.keyword_input.setPlaceholderText("YouTube search keyword")
        
        # Video URL input
        url_label = QLabel("Video URL:")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://youtu.be/XXXXX")
        
        # Max parallel
        parallel_label = QLabel("Max parallel:")
        self.parallel_spin = QSpinBox()
        self.parallel_spin.setValue(5)
        self.parallel_spin.setMinimum(1)
        self.parallel_spin.setMaximum(100)
        
        layout.addWidget(keyword_label)
        layout.addWidget(self.keyword_input, 1)
        layout.addWidget(url_label)
        layout.addWidget(self.url_input, 1)
        layout.addWidget(parallel_label)
        layout.addWidget(self.parallel_spin)
        
        return widget
    
    def _create_main_content(self) -> QSplitter:
        """Create main content area with splitter"""
        from PyQt5.QtWidgets import QSplitter
        splitter = QSplitter(Qt.Horizontal)
        
        # Left: Device table
        device_table_widget = self._create_device_table()
        splitter.addWidget(device_table_widget)
        
        # Right: Control panel
        control_panel_widget = self._create_control_panel()
        splitter.addWidget(control_panel_widget)
        
        # Set initial sizes (40% left, 60% right)
        splitter.setSizes([500, 700])
        
        return splitter
    
    def _create_device_table(self) -> QGroupBox:
        """Create device table with action cells"""
        group = QGroupBox()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Table
        self.device_table = QTableWidget()
        self.device_table.setColumnCount(10)
        self.device_table.setHorizontalHeaderLabels([
            "", "Model", "Serial / IP", "Battery", "Like", "Dis", "Sub", "Cmt", "Status", "Prg%"
        ])
        
        # Styling
        self.device_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.device_table.setAlternatingRowColors(True)
        self.device_table.setSelectionBehavior(QTableWidget.SelectRows)
        
        layout.addWidget(self.device_table)
        
        # Bottom controls
        bottom_layout = QHBoxLayout()
        
        # Checkboxes
        self.check_all = QCheckBox("✅ All")
        self.check_none = QCheckBox("☐ None")
        self.check_all.stateChanged.connect(self.select_all_devices)
        self.check_none.stateChanged.connect(self.deselect_all_devices)
        
        bottom_layout.addWidget(self.check_all)
        bottom_layout.addWidget(self.check_none)
        
        # Apply config button
        btn_apply = QPushButton("⚙️ Apply Config to All Selected")
        btn_apply.setStyleSheet("background: #424242; color: white;")
        btn_apply.clicked.connect(self.apply_config)
        bottom_layout.addWidget(btn_apply)
        
        layout.addLayout(bottom_layout)
        
        # Start/Stop buttons
        btn_layout = QHBoxLayout()
        
        self.btn_start = QPushButton("▶️ START AUTOMATION")
        self.btn_start.setFont(QFont("Arial", 12, QFont.Bold))
        self.btn_start.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4CAF50, stop:1 #45a049);
                color: white;
                padding: 12px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #45a049, stop:1 #4CAF50);
            }
        """)
        self.btn_start.clicked.connect(self.start_automation)
        btn_layout.addWidget(self.btn_start)
        
        self.btn_stop = QPushButton("⏹️ STOP ALL")
        self.btn_stop.setFont(QFont("Arial", 12, QFont.Bold))
        self.btn_stop.setStyleSheet("""
            QPushButton {
                background: #757575;
                color: white;
                padding: 12px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: #616161;
            }
        """)
        self.btn_stop.clicked.connect(self.stop_automation)
        btn_layout.addWidget(self.btn_stop)
        
        layout.addLayout(btn_layout)
        
        return group
    
    def _create_control_panel(self) -> QGroupBox:
        """Create right control panel"""
        group = QGroupBox()
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Left sidebar (tabs)
        sidebar = QVBoxLayout()
        
        self.btn_nav = QPushButton("Nav")
        self.btn_nav.setStyleSheet("background: #b71c1c; color: white; font-weight: bold;")
        self.btn_system = QPushButton("System")
        self.btn_youtube = QPushButton("YouTube")
        self.btn_screen = QPushButton("Screen")
        self.btn_apps = QPushButton("Apps")
        self.btn_proxy = QPushButton("Proxy")
        self.btn_profile = QPushButton("Profile")
        self.btn_dev = QPushButton("Dev")
        self.btn_adsense = QPushButton("AdSense")
        
        self._sidebar_buttons = [
            self.btn_nav, self.btn_system, self.btn_youtube, self.btn_screen,
            self.btn_apps, self.btn_proxy, self.btn_profile, self.btn_dev, self.btn_adsense
        ]
        for btn in self._sidebar_buttons:
            btn.setMinimumHeight(35)
            btn.setStyleSheet("background: #1a237e; color: white;")
            sidebar.addWidget(btn)
        
        layout.addLayout(sidebar, 20)
        
        # Right content (stacked functional panels)
        self.control_stack = QStackedWidget()
        self.control_stack.addWidget(self._create_navigation_buttons())   # 0 Nav
        self.control_stack.addWidget(self._create_system_panel())         # 1 System
        self.control_stack.addWidget(self._create_youtube_panel())        # 2 YouTube
        self.control_stack.addWidget(self._create_screen_panel())         # 3 Screen
        self.control_stack.addWidget(self._create_apps_panel())           # 4 Apps
        self.control_stack.addWidget(self._create_proxy_panel())          # 5 Proxy
        self.control_stack.addWidget(self._create_profile_panel())        # 6 Profile
        self.control_stack.addWidget(self._create_dev_panel())            # 7 Dev
        self.control_stack.addWidget(self._create_adsense_panel())        # 8 AdSense
        layout.addWidget(self.control_stack, 80)

        self.btn_nav.clicked.connect(lambda: self._switch_control_tab(0))
        self.btn_system.clicked.connect(lambda: self._switch_control_tab(1))
        self.btn_youtube.clicked.connect(lambda: self._switch_control_tab(2))
        self.btn_screen.clicked.connect(lambda: self._switch_control_tab(3))
        self.btn_apps.clicked.connect(lambda: self._switch_control_tab(4))
        self.btn_proxy.clicked.connect(lambda: self._switch_control_tab(5))
        self.btn_profile.clicked.connect(lambda: self._switch_control_tab(6))
        self.btn_dev.clicked.connect(lambda: self._switch_control_tab(7))
        self.btn_adsense.clicked.connect(lambda: self._switch_control_tab(8))
        self._switch_control_tab(0)
        
        return group

    def _switch_control_tab(self, idx: int):
        if not hasattr(self, "control_stack"):
            return
        self.control_stack.setCurrentIndex(max(0, min(idx, self.control_stack.count() - 1)))
        for i, b in enumerate(self._sidebar_buttons):
            if i == idx:
                b.setStyleSheet("background: #b71c1c; color: white; font-weight: bold;")
            else:
                b.setStyleSheet("background: #1a237e; color: white;")

    def _create_system_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("System Controls"))
        r1 = QHBoxLayout()
        b1 = QPushButton("📶 WiFi ON")
        b1.clicked.connect(lambda: self._run_on_selected("WiFi ON", adb.wifi_enable))
        b2 = QPushButton("📵 WiFi OFF")
        b2.clicked.connect(lambda: self._run_on_selected("WiFi OFF", adb.wifi_disable))
        r1.addWidget(b1); r1.addWidget(b2)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        b3 = QPushButton("📡 Data ON")
        b3.clicked.connect(lambda: self._run_on_selected("Data ON", adb.mobile_data_enable))
        b4 = QPushButton("🚫 Data OFF")
        b4.clicked.connect(lambda: self._run_on_selected("Data OFF", adb.mobile_data_disable))
        r2.addWidget(b3); r2.addWidget(b4)
        lay.addLayout(r2)
        r3 = QHBoxLayout()
        b5 = QPushButton("✈️ Airplane ON")
        b5.clicked.connect(lambda: self._run_on_selected("Airplane ON", adb.airplane_mode_on))
        b6 = QPushButton("🛬 Airplane OFF")
        b6.clicked.connect(lambda: self._run_on_selected("Airplane OFF", adb.airplane_mode_off))
        r3.addWidget(b5); r3.addWidget(b6)
        lay.addLayout(r3)
        b7 = QPushButton("♻️ Reboot Device")
        b7.clicked.connect(lambda: self._run_on_selected("Reboot", adb.reboot))
        lay.addWidget(b7)
        lay.addStretch()
        return w

    def _create_youtube_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("YouTube Controls"))
        b1 = QPushButton("📺 Open YouTube")
        b1.clicked.connect(lambda: self._run_on_selected("Open YouTube", adb.open_youtube))
        lay.addWidget(b1)
        b2 = QPushButton("🔎 Search Keyword")
        b2.clicked.connect(self._yt_search_selected)
        lay.addWidget(b2)
        b3 = QPushButton("▶️ Open Video URL/ID")
        b3.clicked.connect(self._yt_open_video_selected)
        lay.addWidget(b3)
        lay.addStretch()
        return w

    def _create_screen_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Screen Controls"))
        r = QHBoxLayout()
        b1 = QPushButton("📸 Screenshot")
        b1.clicked.connect(self.take_screenshot_selected)
        b2 = QPushButton("🧹 Clear Recents")
        b2.clicked.connect(lambda: self._run_on_selected("Clear Recents", adb.clear_recents))
        r.addWidget(b1); r.addWidget(b2)
        lay.addLayout(r)
        r2 = QHBoxLayout()
        b3 = QPushButton("☀️ Brightness +")
        b3.clicked.connect(lambda: self._run_on_selected("Brightness Up", adb.brightness_up))
        b4 = QPushButton("🌙 Brightness -")
        b4.clicked.connect(lambda: self._run_on_selected("Brightness Down", adb.brightness_down))
        r2.addWidget(b3); r2.addWidget(b4)
        lay.addLayout(r2)
        r3 = QHBoxLayout()
        b5 = QPushButton("📺 Live View Start")
        b5.clicked.connect(self._start_live_view_selected)
        b6 = QPushButton("🛑 Live View Stop")
        b6.clicked.connect(self._stop_live_view_selected)
        r3.addWidget(b5); r3.addWidget(b6)
        lay.addLayout(r3)
        lay.addStretch()
        return w

    def _create_apps_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("App Manager"))
        self.apps_pkg_input = QLineEdit()
        self.apps_pkg_input.setPlaceholderText("Package name (e.g. com.google.android.youtube)")
        lay.addWidget(self.apps_pkg_input)
        r = QHBoxLayout()
        b1 = QPushButton("🚀 Start App")
        b1.clicked.connect(self._start_app_selected)
        b2 = QPushButton("⛔ Stop App")
        b2.clicked.connect(self._stop_app_selected)
        b3 = QPushButton("🗑️ Clear App Data")
        b3.clicked.connect(self._clear_app_selected)
        r.addWidget(b1); r.addWidget(b2); r.addWidget(b3)
        lay.addLayout(r)
        lay.addStretch()
        return w

    def _create_proxy_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Proxy/Network Quick Actions"))
        b1 = QPushButton("📶 WiFi ON")
        b1.clicked.connect(lambda: self._run_on_selected("WiFi ON", adb.wifi_enable))
        b2 = QPushButton("📵 WiFi OFF")
        b2.clicked.connect(lambda: self._run_on_selected("WiFi OFF", adb.wifi_disable))
        b3 = QPushButton("📡 Data ON")
        b3.clicked.connect(lambda: self._run_on_selected("Data ON", adb.mobile_data_enable))
        b4 = QPushButton("🚫 Data OFF")
        b4.clicked.connect(lambda: self._run_on_selected("Data OFF", adb.mobile_data_disable))
        for b in (b1, b2, b3, b4):
            lay.addWidget(b)
        lay.addStretch()
        return w

    def _create_profile_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Profile / Batch"))
        b = QPushButton("⚙️ Apply Keyword/URL Config")
        b.clicked.connect(self.apply_config)
        lay.addWidget(b)
        lay.addWidget(QLabel("Use top Keyword/Video URL + select devices."))
        lay.addStretch()
        return w

    def _create_dev_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Developer Tools"))
        b1 = QPushButton("🧪 ADB Version")
        b1.clicked.connect(lambda: self.log(f"ADB: {adb.adb_path_info()}"))
        b2 = QPushButton("🔍 Refresh Device Status")
        b2.clicked.connect(self.scan_devices)
        b3 = QPushButton("🧵 Enable WiFi ADB (selected)")
        b3.clicked.connect(self.enable_wifi_adb)
        lay.addWidget(b1); lay.addWidget(b2); lay.addWidget(b3)
        lay.addStretch()
        return w

    def _create_adsense_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("AdSense / Website Quick"))
        b = QPushButton("🌐 Open URL from top input")
        b.clicked.connect(self._open_url_selected)
        lay.addWidget(b)
        lay.addWidget(QLabel("Set URL in top 'Video URL' box for now."))
        lay.addStretch()
        return w
    
    def _create_navigation_buttons(self) -> QWidget:
        """Create navigation button panel"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Status bar
        self.lbl_control_status = QLabel("🟢 CONTROLLING: Select device row(s) from table")
        self.lbl_control_status.setStyleSheet("background: #1b5e20; color: white; padding: 8px; font-weight: bold;")
        layout.addWidget(self.lbl_control_status)
        
        # Navigation section
        nav_group = QGroupBox("Navigation Buttons")
        nav_layout = QVBoxLayout(nav_group)
        
        # Swipe buttons
        swipe_layout = QHBoxLayout()
        btn_swipe_up = QPushButton("⬆️ Swipe Up")
        btn_swipe_up.setStyleSheet("background: #1976D2; color: white;")
        btn_swipe_up.clicked.connect(lambda: self._run_on_selected("Swipe Up", adb.swipe_up))
        swipe_layout.addWidget(btn_swipe_up)
        nav_layout.addLayout(swipe_layout)
        
        # Back, Home, Recents
        action_layout = QHBoxLayout()
        btn_back = QPushButton("◀ BACK")
        btn_back.setStyleSheet("background: #d32f2f; color: white; font-weight: bold;")
        btn_back.clicked.connect(lambda: self._run_on_selected("Back", adb.press_back))
        btn_home = QPushButton("● HOME")
        btn_home.setStyleSheet("background: #388E3C; color: white; font-weight: bold;")
        btn_home.clicked.connect(lambda: self._run_on_selected("Home", adb.press_home))
        btn_recents = QPushButton("■ RECENTS")
        btn_recents.setStyleSheet("background: #1976D2; color: white; font-weight: bold;")
        btn_recents.clicked.connect(lambda: self._run_on_selected("Recents", adb.press_recent))
        
        action_layout.addWidget(btn_back)
        action_layout.addWidget(btn_home)
        action_layout.addWidget(btn_recents)
        nav_layout.addLayout(action_layout)
        
        # Swipe down
        swipe_layout2 = QHBoxLayout()
        btn_swipe_down = QPushButton("⬇️ Swipe Down")
        btn_swipe_down.setStyleSheet("background: #1976D2; color: white;")
        btn_swipe_down.clicked.connect(lambda: self._run_on_selected("Swipe Down", adb.swipe_down))
        swipe_layout2.addWidget(btn_swipe_down)
        nav_layout.addLayout(swipe_layout2)
        
        # Swipe L/R and Notif Bar
        mid_layout = QHBoxLayout()
        btn_swipe_l = QPushButton("◀ Swipe L")
        btn_swipe_l.clicked.connect(lambda: self._run_on_selected("Swipe Left", adb.swipe_left))
        btn_notif = QPushButton("🔔 Notif Bar")
        btn_notif.setStyleSheet("background: #7B1FA2; color: white;")
        btn_notif.clicked.connect(lambda: self._run_on_selected("Open Notifications", adb.open_notifications))
        btn_swipe_r = QPushButton("Swipe R ▶")
        btn_swipe_r.clicked.connect(lambda: self._run_on_selected("Swipe Right", adb.swipe_right))
        
        mid_layout.addWidget(btn_swipe_l)
        mid_layout.addWidget(btn_notif)
        mid_layout.addWidget(btn_swipe_r)
        nav_layout.addLayout(mid_layout)
        
        layout.addWidget(nav_group)
        
        # Volume & Screen Power
        vol_group = QGroupBox("Volume & Screen Power")
        vol_layout = QVBoxLayout(vol_group)
        
        vol_row1 = QHBoxLayout()
        btn_vol_up = QPushButton("🔊 Vol +")
        btn_vol_up.clicked.connect(lambda: self._run_on_selected("Volume Up", adb.volume_up))
        btn_vol_down = QPushButton("🔉 Vol -")
        btn_vol_down.clicked.connect(lambda: self._run_on_selected("Volume Down", adb.volume_down))
        vol_row1.addWidget(btn_vol_up)
        vol_row1.addWidget(btn_vol_down)
        btn_br_up = QPushButton("☀️ Br +")
        btn_br_up.clicked.connect(lambda: self._run_on_selected("Brightness Up", adb.brightness_up))
        btn_br_down = QPushButton("🌙 Br -")
        btn_br_down.clicked.connect(lambda: self._run_on_selected("Brightness Down", adb.brightness_down))
        vol_row1.addWidget(btn_br_up)
        vol_row1.addWidget(btn_br_down)
        vol_layout.addLayout(vol_row1)
        
        vol_row2 = QHBoxLayout()
        btn_wake = QPushButton("🔓 Wake/Unlock")
        btn_wake.setStyleSheet("background: #F57C00; color: white;")
        btn_wake.clicked.connect(lambda: self._run_on_selected("Wake Screen", adb.wake_screen))
        btn_lock = QPushButton("🔒 Lock Screen")
        btn_lock.clicked.connect(lambda: self._run_on_selected("Lock Screen", adb.lock_screen))
        vol_row2.addWidget(btn_wake)
        vol_row2.addWidget(btn_lock)
        vol_layout.addLayout(vol_row2)
        
        vol_row3 = QHBoxLayout()
        btn_screenshot = QPushButton("📸 Screenshot")
        btn_screenshot.setStyleSheet("background: #7B1FA2; color: white;")
        btn_screenshot.clicked.connect(self.take_screenshot_selected)
        btn_clear = QPushButton("🗑️ Clear Recents")
        btn_clear.clicked.connect(lambda: self._run_on_selected("Clear Recents", adb.clear_recents))
        vol_row3.addWidget(btn_screenshot)
        vol_row3.addWidget(btn_clear)
        vol_layout.addLayout(vol_row3)
        
        layout.addWidget(vol_group)
        
        # Screen Pinning
        pin_group = QGroupBox("Screen Pinning")
        pin_layout = QHBoxLayout(pin_group)
        btn_pin = QPushButton("📌 Pin Screen")
        btn_pin.setStyleSheet("background: #00695C; color: white;")
        btn_pin.clicked.connect(lambda: self._run_on_selected("Screen Pin", adb.screen_pin))
        btn_unpin = QPushButton("❌ Unpin")
        btn_unpin.clicked.connect(lambda: self._run_on_selected("Screen Unpin", adb.screen_unpin))
        pin_layout.addWidget(btn_pin)
        pin_layout.addWidget(btn_unpin)
        layout.addWidget(pin_group)
        
        layout.addStretch()
        
        return widget
    
    def _create_activity_log(self) -> QGroupBox:
        """Create activity log panel"""
        group = QGroupBox("Activity Log")
        layout = QVBoxLayout(group)
        
        self.log_text = QTextEdit()
        self.log_text.setStyleSheet("""
            QTextEdit {
                background: #1e1e1e;
                color: #4CAF50;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
            }
        """)
        self.log_text.setReadOnly(True)
        
        layout.addWidget(self.log_text)
        
        # Clear button
        btn_clear = QPushButton("Clear")
        btn_clear.setMaximumWidth(100)
        btn_clear.clicked.connect(self.log_text.clear)
        layout.addWidget(btn_clear)
        
        return group
    
    def _setup_bottom_tabs(self):
        """Setup bottom tabs content"""
        # Phones tab (current)
        phones_widget = QWidget()
        phones_layout = QVBoxLayout(phones_widget)
        phones_label = QLabel("Device management and monitoring")
        phones_label.setAlignment(Qt.AlignCenter)
        phones_layout.addWidget(phones_label)
        self.bottom_tabs.addTab(phones_widget, "📱 Phones")
        
        # App Manager tab
        app_widget = self._create_bottom_app_manager_tab()
        self.bottom_tabs.addTab(app_widget, "📦 App Manager")
        
        # Screen View tab
        screen_widget = self._create_bottom_screen_view_tab()
        self.bottom_tabs.addTab(screen_widget, "📺 Screen View")
        
        # Simple Scheduler tab
        scheduler_widget = self._create_bottom_scheduler_tab()
        self.bottom_tabs.addTab(scheduler_widget, "⏰ Simple Scheduler")
        
        # Enhanced tab
        enhanced_widget = self._create_bottom_enhanced_tab()
        self.bottom_tabs.addTab(enhanced_widget, "⚡ Enhanced")
        
        # Warmup Automation tab
        warmup_widget = self._create_bottom_warmup_tab()
        self.bottom_tabs.addTab(warmup_widget, "🔥 Warmup_Automation")
        
        # NEW: Jarvis Tab
        jarvis_widget = self._create_jarvis_tab()
        self.bottom_tabs.addTab(jarvis_widget, "🤖 JARVIS")

    def _create_bottom_app_manager_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Package name:"))
        self.bottom_pkg_input = QLineEdit()
        self.bottom_pkg_input.setPlaceholderText("com.google.android.youtube")
        lay.addWidget(self.bottom_pkg_input)
        r = QHBoxLayout()
        b1 = QPushButton("Start")
        b1.clicked.connect(self._bottom_start_app)
        b2 = QPushButton("Stop")
        b2.clicked.connect(self._bottom_stop_app)
        b3 = QPushButton("Clear Data")
        b3.clicked.connect(self._bottom_clear_app)
        r.addWidget(b1); r.addWidget(b2); r.addWidget(b3)
        lay.addLayout(r)
        lay.addWidget(QLabel("APK path (optional install):"))
        self.bottom_apk_input = QLineEdit()
        self.bottom_apk_input.setPlaceholderText("D:/path/app.apk")
        lay.addWidget(self.bottom_apk_input)
        b4 = QPushButton("Install APK")
        b4.clicked.connect(self._bottom_install_apk)
        lay.addWidget(b4)
        lay.addStretch()
        return w

    def _create_bottom_screen_view_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.screenview_label = QLabel("No capture yet")
        self.screenview_label.setAlignment(Qt.AlignCenter)
        self.screenview_label.setMinimumHeight(240)
        self.screenview_label.setStyleSheet("background:#1e1e1e;border:1px solid #555;")
        lay.addWidget(self.screenview_label)
        b = QPushButton("Refresh Screenshot Preview")
        b.clicked.connect(self._screenview_refresh)
        lay.addWidget(b)
        r = QHBoxLayout()
        b2 = QPushButton("📺 Start Live View")
        b2.clicked.connect(self._start_live_view_selected)
        b3 = QPushButton("🛑 Stop Live View")
        b3.clicked.connect(self._stop_live_view_selected)
        r.addWidget(b2); r.addWidget(b3)
        lay.addLayout(r)
        return w

    def _create_bottom_scheduler_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Run Apply Config at HH:MM (24h)"))
        self.scheduler_time_input = QLineEdit()
        self.scheduler_time_input.setPlaceholderText("13:45")
        lay.addWidget(self.scheduler_time_input)
        r = QHBoxLayout()
        b1 = QPushButton("Start Schedule")
        b1.clicked.connect(self._start_simple_schedule)
        b2 = QPushButton("Cancel Schedule")
        b2.clicked.connect(self._cancel_simple_schedule)
        r.addWidget(b1); r.addWidget(b2)
        lay.addLayout(r)
        self.scheduler_status_label = QLabel("Scheduler idle")
        lay.addWidget(self.scheduler_status_label)
        lay.addStretch()
        return w

    def _create_bottom_enhanced_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        b1 = QPushButton("Device Smoke Test (selected)")
        b1.clicked.connect(self._run_selected_smoke_test)
        b2 = QPushButton("Open YouTube + Search + Screenshot")
        b2.clicked.connect(self._enhanced_quick_flow)
        lay.addWidget(b1); lay.addWidget(b2)
        lay.addStretch()
        return w

    def _create_bottom_warmup_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.warmup_secs_spin = QSpinBox()
        self.warmup_secs_spin.setRange(5, 300)
        self.warmup_secs_spin.setValue(30)
        lay.addWidget(QLabel("Warmup seconds"))
        lay.addWidget(self.warmup_secs_spin)
        b = QPushButton("Run Warmup (selected devices)")
        b.clicked.connect(self._run_warmup_selected)
        lay.addWidget(b)
        lay.addStretch()
        return w
    

    
    def _create_jarvis_tab(self) -> QWidget:
        """Create Jarvis voice control tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # Header
        header = QLabel(" JARVIS VOICE CONTROL")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #FFD700; padding: 12px; background: #1a237e; border-radius: 8px;")
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)
        
        # Status
        self.jarvis_status = QLabel("Status: ⚪ Inactive")
        self.jarvis_status.setFont(QFont("Arial", 12))
        self.jarvis_status.setStyleSheet("padding: 8px; background: #2d2d2d; border-radius: 4px;")
        layout.addWidget(self.jarvis_status)
        
        # Voice button
        self.btn_jarvis_activate = QPushButton("🎤 Activate Jarvis Voice")
        self.btn_jarvis_activate.setFont(QFont("Arial", 14, QFont.Bold))
        self.btn_jarvis_activate.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF6F00, stop:1 #FF8F00);
                color: white;
                padding: 15px;
                border-radius: 10px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF8F00, stop:1 #FF6F00);
            }
        """)
        self.btn_jarvis_activate.clicked.connect(self.toggle_jarvis_voice)
        layout.addWidget(self.btn_jarvis_activate)
        
        # Command log
        log_label = QLabel("Voice Command Log:")
        log_label.setFont(QFont("Arial", 11, QFont.Bold))
        layout.addWidget(log_label)
        
        self.jarvis_log = QTextEdit()
        self.jarvis_log.setStyleSheet("""
            QTextEdit {
                background: #1e1e1e;
                color: #FFD700;
                font-family: 'Consolas', monospace;
                font-size: 11px;
            }
        """)
        self.jarvis_log.setReadOnly(True)
        self.jarvis_log.setMaximumHeight(200)
        layout.addWidget(self.jarvis_log)
        
        # Example commands
        example_label = QLabel("💡 Example Commands:")
        example_label.setFont(QFont("Arial", 10, QFont.Bold))
        layout.addWidget(example_label)
        
        examples = QTextEdit()
        examples.setReadOnly(True)
        examples.setStyleSheet("background: #2d2d2d; color: #BB86FC;")
        examples.setText(
            "• \"Jarvis, start automation\"\n"
            "• \"Jarvis, scan devices\"\n"
            "• \"Jarvis, like video on device 1\"\n"
            "• \"Jarvis, rotate proxy\"\n"
            "• \"Jarvis, what's the status?\""
        )
        examples.setMaximumHeight(120)
        layout.addWidget(examples)
        
        return widget
    
    def _setup_timers(self):
        """Setup periodic timers"""
        # Device status update timer
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self.update_device_status)
        self.status_timer.start(10000)  # Every 10 seconds
    
    # ============================================================
    # Slot Functions
    # ============================================================
    
    def log(self, message: str, level: str = "info"):
        """Add message to activity log"""
        timestamp = datetime.now().strftime("[%H:%M:%S]")
        color = "#4CAF50" if level == "success" else "#F44336" if level == "error" else "#FFC107"
        self.log_text.append(f'<span style="color: #888">{timestamp}</span> <span style="color: {color}">{message}</span>')
    
    def connect_all_devices(self):
        """Connect to all devices in IP list"""
        raw = self.ip_text.toPlainText().strip()
        ips = [x.strip() for x in raw.splitlines() if x.strip()]
        if not ips:
            self.log("⚠️ No IPs entered (example: 192.168.1.44:5555)", "warning")
            return
        self.log(f"🔗 Connecting to {len(ips)} target(s)...")
        result = adb.connect_many(ips)
        ok_count = 0
        for ip, (ok, msg) in result.items():
            if ok:
                ok_count += 1
                self.log(f"✅ {ip}: {msg}", "success")
            else:
                self.log(f"❌ {ip}: {msg}", "error")
        self.log(f"🔌 Connected {ok_count}/{len(result)}", "success" if ok_count else "warning")
        self.scan_devices()
    
    def scan_devices(self):
        """Scan for connected devices"""
        self.log("🔍 Scanning ADB devices...")
        devices = adb.list_devices()
        self.devices_cache = devices
        self.device_table.setRowCount(0)
        for i, d in enumerate(devices):
            self.device_table.insertRow(i)
            chk = QCheckBox()
            chk.setChecked(bool(d.get("online")))
            self.device_table.setCellWidget(i, 0, chk)
            self.device_table.setItem(i, 1, QTableWidgetItem(d.get("model", "?")))
            self.device_table.setItem(i, 2, QTableWidgetItem(d.get("serial", "")))
            batt = d.get("battery")
            self.device_table.setItem(i, 3, QTableWidgetItem(f"{batt}%" if isinstance(batt, int) else "-"))
            for col in (4, 5, 6, 7):
                c = QCheckBox()
                c.setChecked(False)
                self.device_table.setCellWidget(i, col, c)
            st = "Online" if d.get("online") else d.get("state", "offline")
            st_item = QTableWidgetItem(st)
            if d.get("online"):
                st_item.setForeground(QColor("#4CAF50"))
            else:
                st_item.setForeground(QColor("#F44336"))
            self.device_table.setItem(i, 8, st_item)
            self.device_table.setItem(i, 9, QTableWidgetItem("0%"))
        self.log(f"📱 Found {len(devices)} device(s)", "success" if devices else "warning")
    
    def pair_new_phone(self):
        """Pair new phone"""
        text, ok = QInputDialog.getText(self, "Pair New Phone", "Enter phone IP:PORT (example 192.168.1.50:5555)")
        if not ok or not (text or "").strip():
            return
        target = text.strip()
        res = adb.connect_many([target]).get(target, (False, "connect failed"))
        self.log(f"{'✅' if res[0] else '❌'} Pair {target}: {res[1]}", "success" if res[0] else "error")
        self.scan_devices()
    
    def restart_adb(self):
        """Restart ADB server"""
        self.log("🔄 Restarting ADB server...")
        ok, msg = adb.restart_adb_server()
        self.log(f"{'✅' if ok else '❌'} {msg or 'ADB restart finished'}", "success" if ok else "error")
        self.scan_devices()

    def reload_tool(self):
        """Restart app process to load latest code changes."""
        if self.is_running:
            ans = QMessageBox.question(
                self,
                "Reload Tool",
                "Automation abhi running hai. Reload karoge to current run stop hoga.\n\nContinue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        else:
            ans = QMessageBox.question(
                self,
                "Reload Tool",
                "Tool ko restart karke latest updates load karne hain?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if ans != QMessageBox.Yes:
                return

        exe = sys.executable
        args = sys.argv[:] if sys.argv else []
        if not QProcess.startDetached(exe, args):
            QMessageBox.warning(self, "Reload failed", "Auto-reload start nahi ho paya. Please manually reopen tool.")
            return
        self.log("♻️ Reloading tool for latest updates...", "success")
        QApplication.quit()
    
    def enable_wifi_adb(self):
        """Enable WiFi ADB"""
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Select at least one online device first", "warning")
            return
        for s in serials:
            ok, msg = adb.wifi_adb_connect(s)
            self.log(f"{'✅' if ok else '❌'} WiFi ADB {s}: {msg}", "success" if ok else "error")
        self.scan_devices()
    
    def select_all_devices(self, *_):
        """Select all devices in table"""
        for row in range(self.device_table.rowCount()):
            checkbox = self.device_table.cellWidget(row, 0)
            if checkbox:
                checkbox.setChecked(True)
    
    def deselect_all_devices(self, *_):
        """Deselect all devices"""
        for row in range(self.device_table.rowCount()):
            checkbox = self.device_table.cellWidget(row, 0)
            if checkbox:
                checkbox.setChecked(False)
    
    def apply_config(self):
        """Apply configuration to selected devices"""
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ No selected devices", "warning")
            return
        kw = self.keyword_input.text().strip()
        url = self.url_input.text().strip()
        for s in serials:
            if url:
                adb.open_youtube_video(s, url)
                self.log(f"▶️ {s}: opened video URL")
            elif kw:
                adb.open_youtube_search(s, kw)
                self.log(f"🔎 {s}: searched '{kw[:40]}'")
            else:
                adb.open_youtube(s)
                self.log(f"📺 {s}: opened YouTube")
    
    def start_automation(self):
        """Start automation"""
        if not self.is_running:
            self.is_running = True
            self.btn_start.setEnabled(False)
            self.btn_stop.setEnabled(True)
            self.log("▶️ Starting automation...", "success")
        else:
            self.log("⚠️ Automation already running", "warning")
    
    def stop_automation(self):
        """Stop automation"""
        if self.is_running:
            self.is_running = False
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)
            self.log("⏹️ Stopping automation...", "error")
    
    def update_device_status(self):
        """Update device status periodically"""
        devices = {d.get("serial"): d for d in adb.list_devices()}
        for row in range(self.device_table.rowCount()):
            it = self.device_table.item(row, 2)
            if not it:
                continue
            serial = it.text().strip()
            d = devices.get(serial)
            if not d:
                self.device_table.setItem(row, 8, QTableWidgetItem("offline"))
                continue
            batt = d.get("battery")
            self.device_table.setItem(row, 3, QTableWidgetItem(f"{batt}%" if isinstance(batt, int) else "-"))
            st = "Online" if d.get("online") else d.get("state", "offline")
            self.device_table.setItem(row, 8, QTableWidgetItem(st))
    
    def toggle_jarvis_voice(self):
        """Toggle Jarvis voice control"""
        if self.btn_jarvis_activate.text() == "🎤 Activate Jarvis Voice":
            self.btn_jarvis_activate.setText("⏹️ Deactivate Jarvis Voice")
            self.jarvis_status.setText("Status: 🟢 Active - Listening...")
            self.jarvis_log.append("🎤 Jarvis voice activated")
            self.log("🎤 Jarvis voice activated", "success")
        else:
            self.btn_jarvis_activate.setText("🎤 Activate Jarvis Voice")
            self.jarvis_status.setText("Status: ⚪ Inactive")
            self.jarvis_log.append("⏹️ Jarvis voice deactivated")
            self.log("⏹️ Jarvis voice deactivated")

    def _yt_search_selected(self):
        kw = self.keyword_input.text().strip()
        if not kw:
            self.log("⚠️ Keyword empty", "warning")
            return
        self._run_on_selected(f"YouTube Search: {kw[:40]}", lambda s: adb.open_youtube_search(s, kw))

    def _yt_open_video_selected(self):
        target = self.url_input.text().strip()
        if not target:
            self.log("⚠️ Video URL/ID empty", "warning")
            return
        self._run_on_selected("Open Video", lambda s: adb.open_youtube_video(s, target))

    def _start_app_selected(self):
        pkg = self.apps_pkg_input.text().strip() if hasattr(self, "apps_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package name required", "warning")
            return
        self._run_on_selected(f"Start App: {pkg}", lambda s: adb.start_app(s, pkg))

    def _stop_app_selected(self):
        pkg = self.apps_pkg_input.text().strip() if hasattr(self, "apps_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package name required", "warning")
            return
        self._run_on_selected(f"Stop App: {pkg}", lambda s: adb.stop_app(s, pkg))

    def _clear_app_selected(self):
        pkg = self.apps_pkg_input.text().strip() if hasattr(self, "apps_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package name required", "warning")
            return
        self._run_on_selected(f"Clear App: {pkg}", lambda s: adb.clear_app(s, pkg))

    def _open_url_selected(self):
        u = self.url_input.text().strip()
        if not u:
            self.log("⚠️ URL empty", "warning")
            return
        self._run_on_selected(f"Open URL: {u[:40]}", lambda s: adb.open_url(s, u))

    def _bottom_start_app(self):
        pkg = self.bottom_pkg_input.text().strip() if hasattr(self, "bottom_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package empty", "warning")
            return
        self._run_on_selected(f"Start App: {pkg}", lambda s: adb.start_app(s, pkg))

    def _bottom_stop_app(self):
        pkg = self.bottom_pkg_input.text().strip() if hasattr(self, "bottom_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package empty", "warning")
            return
        self._run_on_selected(f"Stop App: {pkg}", lambda s: adb.stop_app(s, pkg))

    def _bottom_clear_app(self):
        pkg = self.bottom_pkg_input.text().strip() if hasattr(self, "bottom_pkg_input") else ""
        if not pkg:
            self.log("⚠️ Package empty", "warning")
            return
        self._run_on_selected(f"Clear App: {pkg}", lambda s: adb.clear_app(s, pkg))

    def _bottom_install_apk(self):
        apk = self.bottom_apk_input.text().strip() if hasattr(self, "bottom_apk_input") else ""
        if not apk:
            self.log("⚠️ APK path empty", "warning")
            return
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Select device(s) first", "warning")
            return
        for s in serials:
            ok, msg = adb.install_apk(s, apk)
            self.log(f"{'✅' if ok else '❌'} Install APK {s}: {msg}", "success" if ok else "error")

    def _screenview_refresh(self):
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Screen View: select one device", "warning")
            return
        s = serials[0]
        shot_dir = os.path.join(os.path.dirname(__file__), "screenshots")
        os.makedirs(shot_dir, exist_ok=True)
        path = os.path.join(shot_dir, f"preview_{s.replace(':','_').replace('/','_')}.png")
        ok = adb.take_screenshot_file(s, path)
        if not ok:
            self.log(f"❌ Preview screenshot failed: {s}", "error")
            return
        pix = QPixmap(path)
        if pix.isNull():
            self.log("❌ Failed to load preview image", "error")
            return
        self.screenview_label.setPixmap(pix.scaled(640, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.log(f"📺 Preview refreshed: {s}", "success")

    def _start_simple_schedule(self):
        t = self.scheduler_time_input.text().strip() if hasattr(self, "scheduler_time_input") else ""
        if len(t) != 5 or t[2] != ":":
            self.log("⚠️ Invalid time, use HH:MM", "warning")
            return
        try:
            hh = int(t[:2]); mm = int(t[3:])
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError()
        except Exception:
            self.log("⚠️ Invalid time, use HH:MM", "warning")
            return
        now = datetime.now()
        target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if target <= now:
            from datetime import timedelta
            target = now + timedelta(days=1)
            target = target.replace(hour=hh, minute=mm, second=0, microsecond=0)
        ms = int((target - now).total_seconds() * 1000)
        if self.simple_schedule_timer:
            self.simple_schedule_timer.stop()
        self.simple_schedule_timer = QTimer(self)
        self.simple_schedule_timer.setSingleShot(True)
        self.simple_schedule_timer.timeout.connect(self._scheduled_apply_config)
        self.simple_schedule_timer.start(max(1000, ms))
        self.scheduler_status_label.setText(f"Scheduled at {t}")
        self.log(f"⏰ Scheduled apply-config at {t}", "success")

    def _cancel_simple_schedule(self):
        if self.simple_schedule_timer:
            self.simple_schedule_timer.stop()
        self.scheduler_status_label.setText("Scheduler idle")
        self.log("⏹️ Scheduler cancelled")

    def _scheduled_apply_config(self):
        self.scheduler_status_label.setText("Running scheduled apply...")
        self.apply_config()
        self.log("✅ Scheduled apply-config executed", "success")

    def _run_selected_smoke_test(self):
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Select device(s) for smoke test", "warning")
            return
        for s in serials:
            try:
                adb.wake_screen(s); adb.press_home(s); adb.open_notifications(s)
                adb.swipe_down(s); adb.swipe_up(s); adb.lock_screen(s)
                self.log(f"🧪 Smoke test PASS: {s}", "success")
            except Exception as e:
                self.log(f"🧪 Smoke test FAIL {s}: {e}", "error")

    def _enhanced_quick_flow(self):
        kw = self.keyword_input.text().strip() or "youtube"
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Select device(s) first", "warning")
            return
        for s in serials:
            try:
                adb.open_youtube(s)
                adb.open_youtube_search(s, kw)
                self.log(f"⚡ Quick flow done: {s}", "success")
            except Exception as e:
                self.log(f"⚡ Quick flow fail {s}: {e}", "error")

    def _run_warmup_selected(self):
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Select device(s) for warmup", "warning")
            return
        secs = int(self.warmup_secs_spin.value()) if hasattr(self, "warmup_secs_spin") else 30
        rounds = max(1, secs // 5)
        for s in serials:
            try:
                adb.wake_screen(s)
                for _ in range(rounds):
                    adb.swipe_up(s); adb.swipe_down(s)
                self.log(f"🔥 Warmup completed {s} ({secs}s approx)", "success")
            except Exception as e:
                self.log(f"🔥 Warmup fail {s}: {e}", "error")

    def _scrcpy_path(self) -> str:
        env = (os.environ.get("SCRCPY_PATH") or "").strip().strip('"')
        if env and os.path.isfile(env):
            return env
        p = shutil.which("scrcpy")
        if p:
            return p
        local_base = os.path.join(os.path.dirname(__file__), "tools", "scrcpy-win64-v3.3.4")
        candidates = [
            os.path.join(local_base, "scrcpy.exe"),
            os.path.join(local_base, "scrcpy-win64-v3.3.4", "scrcpy.exe"),
            r"C:\scrcpy\scrcpy.exe",
            r"C:\Program Files\scrcpy\scrcpy.exe",
            os.path.join(os.path.expandvars(r"%LOCALAPPDATA%"), "Programs", "scrcpy", "scrcpy.exe"),
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        return ""

    def _start_live_view_selected(self):
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Live View: select device(s) first", "warning")
            return
        scrcpy = self._scrcpy_path()
        if not scrcpy:
            self.log("❌ scrcpy not found. Install scrcpy or set SCRCPY_PATH", "error")
            QMessageBox.warning(
                self,
                "scrcpy missing",
                "scrcpy नहीं मिला.\n\nInstall scrcpy or set env SCRCPY_PATH to scrcpy.exe path.",
            )
            return
        for s in serials:
            prev = self.scrcpy_processes.get(s)
            if prev and prev.state() != QProcess.NotRunning:
                self.log(f"ℹ️ Live view already running: {s}")
                continue
            proc = QProcess(self)
            proc.setProgram(scrcpy)
            proc.setArguments(["-s", s, "--window-title", f"MMB Live - {s}", "--always-on-top"])
            proc.start()
            if not proc.waitForStarted(3000):
                self.log(f"❌ Live view start failed: {s}", "error")
                continue
            self.scrcpy_processes[s] = proc
            self.log(f"📺 Live view started: {s}", "success")

    def _stop_live_view_selected(self):
        serials = self._selected_serials()
        if not serials:
            serials = list(self.scrcpy_processes.keys())
        if not serials:
            self.log("ℹ️ No live view process to stop")
            return
        for s in serials:
            proc = self.scrcpy_processes.get(s)
            if not proc:
                continue
            if proc.state() != QProcess.NotRunning:
                proc.terminate()
                if not proc.waitForFinished(1500):
                    proc.kill()
            self.scrcpy_processes.pop(s, None)
            self.log(f"🛑 Live view stopped: {s}")

    def _selected_serials(self) -> List[str]:
        serials: List[str] = []
        for row in range(self.device_table.rowCount()):
            chk = self.device_table.cellWidget(row, 0)
            it = self.device_table.item(row, 2)
            if chk and chk.isChecked() and it and it.text().strip():
                serials.append(it.text().strip())
        return serials

    def _run_on_selected(self, action_name: str, fn):
        serials = self._selected_serials()
        if not serials:
            self.log(f"⚠️ {action_name}: select at least one device", "warning")
            return
        self.lbl_control_status.setText(f"🟢 ACTION: {action_name} on {len(serials)} device(s)")
        for s in serials:
            try:
                out = fn(s)
                if isinstance(out, tuple) and len(out) >= 2 and isinstance(out[0], bool):
                    ok = bool(out[0])
                    msg = str(out[1])
                    self.log(f"{'✅' if ok else '❌'} {action_name} {s}: {msg}", "success" if ok else "error")
                else:
                    self.log(f"✅ {action_name}: {s}", "success")
            except Exception as e:
                self.log(f"❌ {action_name} {s}: {e}", "error")

    def take_screenshot_selected(self):
        serials = self._selected_serials()
        if not serials:
            self.log("⚠️ Screenshot: select at least one device", "warning")
            return
        shot_dir = os.path.join(os.path.dirname(__file__), "screenshots")
        os.makedirs(shot_dir, exist_ok=True)
        for s in serials:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe = s.replace(":", "_").replace("/", "_").replace("\\", "_")
            path = os.path.join(shot_dir, f"{safe}_{ts}.png")
            ok = adb.take_screenshot_file(s, path)
            if ok:
                self.log(f"📸 Screenshot saved: {path}", "success")
            else:
                self.log(f"❌ Screenshot failed: {s}", "error")


# ============================================================
# Main Entry Point
# ============================================================

def main():
    """Main entry point"""
    app = QApplication(sys.argv)
    
    # Set application style
    app.setStyle("Fusion")
    
    # Dark theme
    dark_palette = QPalette()
    dark_palette.setColor(QPalette.Window, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.WindowText, Qt.white)
    dark_palette.setColor(QPalette.Base, QColor(25, 25, 25))
    dark_palette.setColor(QPalette.AlternateBase, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.ToolTipBase, Qt.white)
    dark_palette.setColor(QPalette.ToolTipText, Qt.white)
    dark_palette.setColor(QPalette.Text, Qt.white)
    dark_palette.setColor(QPalette.Button, QColor(53, 53, 53))
    dark_palette.setColor(QPalette.ButtonText, Qt.white)
    dark_palette.setColor(QPalette.BrightText, Qt.red)
    dark_palette.setColor(QPalette.Link, QColor(42, 130, 218))
    dark_palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
    dark_palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(dark_palette)
    
    # Create and show window
    window = MMBJarvisWindow()
    window.show()
    
    print("🚀 MMB Jarvis - GOD MODE launched!")
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
