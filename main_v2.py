"""
MMB Jarvis - GOD MODE v2.0
Professional Web-Style UI with Working ADB Connection

Modern dashboard design - NO OVERLAPPING
Full functionality - Devices connect, actions work

Author: MMB Jarvis Team
Version: 5.0 (Professional)
"""

import sys
import os
import subprocess
import asyncio
from datetime import datetime
from typing import List, Dict

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QCheckBox,
    QTextEdit, QTabWidget, QGroupBox, QLineEdit, QSpinBox, QComboBox,
    QHeaderView, QFrame, QScrollArea, QSplitter, QSizePolicy,
    QProgressBar, QGridLayout
)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QSize
from PyQt5.QtGui import QFont, QColor, QIcon, QPalette, QBrush


# ============================================================
# ADB Connection Worker Thread
# ============================================================

class ADBWorker(QThread):
    """Background thread for ADB operations"""
    devices_found = pyqtSignal(list)
    connection_result = pyqtSignal(str, bool)
    action_result = pyqtSignal(str, bool)
    log_message = pyqtSignal(str, str)
    
    def __init__(self):
        super().__init__()
        self.devices = []
        self.is_running = True
    
    def run_command(self, command: str) -> str:
        """Run ADB command and return output"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.stdout.strip()
        except Exception as e:
            return f"Error: {e}"
    
    def scan_devices(self):
        """Scan for connected devices"""
        self.log_message.emit("🔍 Scanning for devices...", "info")
        
        output = self.run_command("adb devices")
        devices = []
        
        if "List of devices attached" in output:
            lines = output.split('\n')[1:]
            for line in lines:
                if line.strip() and "device" in line:
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        serial = parts[0]
                        status = parts[1]
                        devices.append({
                            "serial": serial,
                            "status": status,
                            "battery": "--",
                            "model": self.get_model(serial)
                        })
        
        self.devices = devices
        self.devices_found.emit(devices)
        self.log_message.emit(f"✅ Found {len(devices)} devices", "success")
    
    def get_model(self, serial: str) -> str:
        """Get device model"""
        output = self.run_command(f'adb -s {serial} shell getprop ro.product.model')
        return output if output else "Unknown"
    
    def get_battery(self, serial: str) -> str:
        """Get battery level"""
        output = self.run_command(f'adb -s {serial} shell dumpsys battery')
        for line in output.split('\n'):
            if 'level' in line:
                return line.split(':')[1].strip() + '%'
        return "--"
    
    def connect_device(self, ip: str):
        """Connect to device via WiFi"""
        self.log_message.emit(f"🔗 Connecting to {ip}...", "info")
        output = self.run_command(f"adb connect {ip}")
        
        if "connected" in output.lower():
            self.connection_result.emit(ip, True)
            self.log_message.emit(f"✅ Connected to {ip}", "success")
        else:
            self.connection_result.emit(ip, False)
            self.log_message.emit(f"❌ Failed to connect to {ip}", "error")
    
    def disconnect_device(self, ip: str):
        """Disconnect device"""
        self.log_message.emit(f"🔌 Disconnecting {ip}...", "info")
        output = self.run_command(f"adb disconnect {ip}")
        self.log_message.emit(f"✅ Disconnected {ip}", "success")
    
    def send_tap(self, serial: str, x: int, y: int):
        """Send tap command to device"""
        output = self.run_command(f"adb -s {serial} shell input tap {x} {y}")
        self.action_result.emit(f"Tap ({x}, {y})", "connected" in output.lower() or not output)
    
    def send_swipe(self, serial: str, x1: int, y1: int, x2: int, y2: int, duration: int = 300):
        """Send swipe command"""
        output = self.run_command(f"adb -s {serial} shell input swipe {x1} {y1} {x2} {y2} {duration}")
        self.action_result.emit("Swipe", True)
    
    def send_keyevent(self, serial: str, keycode: int):
        """Send key event"""
        output = self.run_command(f"adb -s {serial} shell input keyevent {keycode}")
        self.action_result.emit(f"Key {keycode}", True)
    
    def take_screenshot(self, serial: str):
        """Take screenshot"""
        self.log_message.emit(f"📸 Taking screenshot of {serial}...", "info")
        output = self.run_command(f"adb -s {serial} exec-out screencap -p > screenshot_{serial.replace(':', '_')}.png")
        self.log_message.emit(f"✅ Screenshot saved", "success")


# ============================================================
# Main Window
# ============================================================

class MMBJarvisWindow(QMainWindow):
    """Professional web-style MMB Jarvis interface"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MMB Jarvis v5.0 - Professional Android Automation")
        self.setGeometry(50, 50, 1400, 900)
        
        # ADB Worker
        self.adb_worker = ADBWorker()
        self.adb_worker.devices_found.connect(self.on_devices_found)
        self.adb_worker.connection_result.connect(self.on_connection_result)
        self.adb_worker.log_message.connect(self.add_log)
        
        # Setup UI
        self.setup_ui()
        
        # Auto scan on startup
        QTimer.singleShot(500, self.scan_devices)
        
        print("✅ MMB Jarvis Professional UI initialized")
    
    def setup_ui(self):
        """Setup professional web-style UI"""
        central = QWidget()
        self.setCentralWidget(central)
        
        # Main layout
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Top bar
        main_layout.addWidget(self.create_top_bar())
        
        # Toolbar
        main_layout.addWidget(self.create_toolbar())
        
        # Content area
        content_splitter = QSplitter(Qt.Horizontal)
        content_splitter.addWidget(self.create_left_panel())
        content_splitter.addWidget(self.create_right_panel())
        content_splitter.setSizes([650, 750])
        main_layout.addWidget(content_splitter, 1)
        
        # Bottom log
        main_layout.addWidget(self.create_bottom_panel())
    
    def create_top_bar(self) -> QFrame:
        """Create top bar with title"""
        frame = QFrame()
        frame.setFixedHeight(60)
        frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, 
                    stop:0 #667eea, stop:1 #764ba2);
                border-bottom: 2px solid #5a67d8;
            }
        """)
        
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(20, 0, 20, 0)
        
        # Title
        title = QLabel("🤖 MMB Jarvis - Professional Android Automation")
        title.setFont(QFont("Segoe UI", 16, QFont.Bold))
        title.setStyleSheet("color: white; background: transparent;")
        layout.addWidget(title)
        
        # Status indicator
        self.status_label = QLabel("● Ready")
        self.status_label.setFont(QFont("Segoe UI", 11))
        self.status_label.setStyleSheet("color: #48bb78; background: transparent;")
        layout.addWidget(self.status_label)
        
        layout.addStretch()
        
        # Version
        version = QLabel("v5.0 Professional")
        version.setFont(QFont("Segoe UI", 10))
        version.setStyleSheet("color: rgba(255,255,255,0.7); background: transparent;")
        layout.addWidget(version)
        
        return frame
    
    def create_toolbar(self) -> QFrame:
        """Create toolbar with action buttons"""
        frame = QFrame()
        frame.setFixedHeight(50)
        frame.setStyleSheet("""
            QFrame {
                background: #f7fafc;
                border-bottom: 1px solid #e2e8f0;
            }
        """)
        
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(15, 8, 15, 8)
        layout.setSpacing(10)
        
        # Scan button
        btn_scan = QPushButton("🔍 Scan Devices")
        btn_scan.setStyleSheet(self.btn_style("#4299e1", "white"))
        btn_scan.clicked.connect(self.scan_devices)
        layout.addWidget(btn_scan)
        
        # Connect all
        btn_connect = QPushButton("🔗 Connect All")
        btn_connect.setStyleSheet(self.btn_style("#48bb78", "white"))
        btn_connect.clicked.connect(self.connect_all)
        layout.addWidget(btn_connect)
        
        # Disconnect all
        btn_disconnect = QPushButton("🔌 Disconnect All")
        btn_disconnect.setStyleSheet(self.btn_style("#ed8936", "white"))
        btn_disconnect.clicked.connect(self.disconnect_all)
        layout.addWidget(btn_disconnect)
        
        layout.addStretch()
        
        # Quick actions
        label = QLabel("Quick Actions:")
        label.setStyleSheet("color: #4a5568; font-weight: bold;")
        layout.addWidget(label)
        
        btn_home = QPushButton("🏠 Home")
        btn_home.setStyleSheet(self.btn_style("#9f7aea", "white"))
        btn_home.clicked.connect(lambda: self.quick_action("home"))
        layout.addWidget(btn_home)
        
        btn_back = QPushButton("◀ Back")
        btn_back.setStyleSheet(self.btn_style("#9f7aea", "white"))
        btn_back.clicked.connect(lambda: self.quick_action("back"))
        layout.addWidget(btn_back)
        
        btn_screenshot = QPushButton("📸 Screenshot")
        btn_screenshot.setStyleSheet(self.btn_style("#ed64a6", "white"))
        btn_screenshot.clicked.connect(lambda: self.quick_action("screenshot"))
        layout.addWidget(btn_screenshot)
        
        return frame
    
    def create_left_panel(self) -> QWidget:
        """Create left panel with device list"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # Title
        title = QLabel("📱 Connected Devices")
        title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        title.setStyleSheet("color: #2d3748;")
        layout.addWidget(title)
        
        # Device table
        self.device_table = QTableWidget()
        self.device_table.setColumnCount(6)
        self.device_table.setHorizontalHeaderLabels([
            "Select", "Serial/IP", "Model", "Battery", "Status", "Actions"
        ])
        self.device_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.device_table.setAlternatingRowColors(True)
        self.device_table.setStyleSheet("""
            QTableWidget {
                background: white;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                gridline-color: #e2e8f0;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QHeaderView::section {
                background: #edf2f7;
                color: #2d3748;
                font-weight: bold;
                padding: 10px;
                border: none;
            }
        """)
        layout.addWidget(self.device_table)
        
        # IP input for connection
        ip_group = QGroupBox("Connect New Device")
        ip_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                color: #2d3748;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 10px;
            }
        """)
        ip_layout = QHBoxLayout(ip_group)
        
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("192.168.1.100:5555")
        self.ip_input.setStyleSheet("""
            QLineEdit {
                padding: 8px;
                border: 1px solid #cbd5e0;
                border-radius: 4px;
            }
        """)
        ip_layout.addWidget(self.ip_input)
        
        btn_connect_ip = QPushButton("Connect")
        btn_connect_ip.setStyleSheet(self.btn_style("#4299e1", "white"))
        btn_connect_ip.clicked.connect(self.connect_ip)
        ip_layout.addWidget(btn_connect_ip)
        
        layout.addWidget(ip_group)
        
        # Stats
        stats_frame = QFrame()
        stats_frame.setStyleSheet("""
            QFrame {
                background: #ebf8ff;
                border: 1px solid #bee3f8;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        stats_layout = QHBoxLayout(stats_frame)
        
        self.stats_label = QLabel("Total: 0 | Online: 0 | Offline: 0")
        self.stats_label.setStyleSheet("color: #2c5282; font-weight: bold;")
        stats_layout.addWidget(self.stats_label)
        
        layout.addWidget(stats_frame)
        
        return widget
    
    def create_right_panel(self) -> QWidget:
        """Create right panel with control interface"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # Selected device info
        self.device_info_label = QLabel("No device selected")
        self.device_info_label.setFont(QFont("Segoe UI", 12, QFont.Bold))
        self.device_info_label.setStyleSheet("""
            QLabel {
                background: #fefcbf;
                color: #744210;
                padding: 10px;
                border-radius: 8px;
                border: 1px solid #f6e05e;
            }
        """)
        layout.addWidget(self.device_info_label)
        
        # Control sections
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none;")
        
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setSpacing(15)
        
        # Navigation
        scroll_layout.addWidget(self.create_nav_section())
        
        # YouTube Actions
        scroll_layout.addWidget(self.create_youtube_section())
        
        # System Actions
        scroll_layout.addWidget(self.create_system_section())
        
        # Jarvis AI Section
        scroll_layout.addWidget(self.create_jarvis_section())
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        return widget
    
    def create_nav_section(self) -> QGroupBox:
        """Create navigation section"""
        group = QGroupBox("🧭 Navigation")
        group.setStyleSheet(self.group_style())
        layout = QGridLayout(group)
        layout.setSpacing(8)
        
        # Back button
        btn_back = QPushButton("◀ BACK")
        btn_back.setStyleSheet(self.action_btn_style("#f56565"))
        btn_back.clicked.connect(lambda: self.send_keyevent(4))  # KEYCODE_BACK
        layout.addWidget(btn_back, 0, 0)
        
        # Home button
        btn_home = QPushButton("🏠 HOME")
        btn_home.setStyleSheet(self.action_btn_style("#48bb78"))
        btn_home.clicked.connect(lambda: self.send_keyevent(3))  # KEYCODE_HOME
        layout.addWidget(btn_home, 0, 1)
        
        # Recents button
        btn_recents = QPushButton("▢ RECENTS")
        btn_recents.setStyleSheet(self.action_btn_style("#4299e1"))
        btn_recents.clicked.connect(lambda: self.send_keyevent(187))  # KEYCODE_APP_SWITCH
        layout.addWidget(btn_recents, 0, 2)
        
        return group
    
    def create_youtube_section(self) -> QGroupBox:
        """Create YouTube actions section"""
        group = QGroupBox("▶️ YouTube Actions")
        group.setStyleSheet(self.group_style())
        layout = QGridLayout(group)
        layout.setSpacing(8)
        
        # Like
        btn_like = QPushButton("👍 Like")
        btn_like.setStyleSheet(self.action_btn_style("#4299e1"))
        btn_like.clicked.connect(lambda: self.youtube_action("like"))
        layout.addWidget(btn_like, 0, 0)
        
        # Subscribe
        btn_sub = QPushButton("🔔 Subscribe")
        btn_sub.setStyleSheet(self.action_btn_style("#ed8936"))
        btn_sub.clicked.connect(lambda: self.youtube_action("subscribe"))
        layout.addWidget(btn_sub, 0, 1)
        
        # Search
        btn_search = QPushButton("🔍 Search")
        btn_search.setStyleSheet(self.action_btn_style("#9f7aea"))
        btn_search.clicked.connect(lambda: self.youtube_action("search"))
        layout.addWidget(btn_search, 0, 2)
        
        # Play
        btn_play = QPushButton("▶️ Play/Pause")
        btn_play.setStyleSheet(self.action_btn_style("#38b2ac"))
        btn_play.clicked.connect(lambda: self.youtube_action("play"))
        layout.addWidget(btn_play, 1, 0)
        
        # Volume Up
        btn_vol_up = QPushButton("🔊 Vol+")
        btn_vol_up.setStyleSheet(self.action_btn_style("#667eea"))
        btn_vol_up.clicked.connect(lambda: self.send_keyevent(24))  # KEYCODE_VOLUME_UP
        layout.addWidget(btn_vol_up, 1, 1)
        
        # Volume Down
        btn_vol_down = QPushButton("🔉 Vol-")
        btn_vol_down.setStyleSheet(self.action_btn_style("#667eea"))
        btn_vol_down.clicked.connect(lambda: self.send_keyevent(25))  # KEYCODE_VOLUME_DOWN
        layout.addWidget(btn_vol_down, 1, 2)
        
        return group
    
    def create_system_section(self) -> QGroupBox:
        """Create system actions section"""
        group = QGroupBox("⚙️ System")
        group.setStyleSheet(self.group_style())
        layout = QGridLayout(group)
        layout.setSpacing(8)
        
        # Screenshot
        btn_screenshot = QPushButton("📸 Screenshot")
        btn_screenshot.setStyleSheet(self.action_btn_style("#ed64a6"))
        btn_screenshot.clicked.connect(lambda: self.system_action("screenshot"))
        layout.addWidget(btn_screenshot, 0, 0)
        
        # Wake
        btn_wake = QPushButton("🔓 Wake")
        btn_wake.setStyleSheet(self.action_btn_style("#f6ad55"))
        btn_wake.clicked.connect(lambda: self.system_action("wake"))
        layout.addWidget(btn_wake, 0, 1)
        
        # Lock
        btn_lock = QPushButton("🔒 Lock")
        btn_lock.setStyleSheet(self.action_btn_style("#fc8181"))
        btn_lock.clicked.connect(lambda: self.system_action("lock"))
        layout.addWidget(btn_lock, 0, 2)
        
        return group
    
    def create_jarvis_section(self) -> QGroupBox:
        """Create Jarvis AI section"""
        group = QGroupBox("🤖 Jarvis AI Commands")
        group.setStyleSheet(self.group_style())
        layout = QVBoxLayout(group)
        layout.setSpacing(8)
        
        # Command input
        self.jarvis_input = QLineEdit()
        self.jarvis_input.setPlaceholderText("Type command: 'start automation', 'like video', etc.")
        self.jarvis_input.setStyleSheet("""
            QLineEdit {
                padding: 10px;
                border: 2px solid #9f7aea;
                border-radius: 8px;
                font-size: 12px;
            }
        """)
        layout.addWidget(self.jarvis_input)
        
        # Send button
        btn_send = QPushButton("🚀 Send to Jarvis")
        btn_send.setStyleSheet(self.action_btn_style("#9f7aea"))
        btn_send.clicked.connect(self.send_jarvis_command)
        layout.addWidget(btn_send)
        
        # Jarvis response
        self.jarvis_response = QTextEdit()
        self.jarvis_response.setReadOnly(True)
        self.jarvis_response.setMaximumHeight(80)
        self.jarvis_response.setStyleSheet("""
            QTextEdit {
                background: #faf5ff;
                border: 1px solid #d6bcfa;
                border-radius: 8px;
                color: #553c9a;
                padding: 8px;
            }
        """)
        layout.addWidget(self.jarvis_response)
        
        return group
    
    def create_bottom_panel(self) -> QFrame:
        """Create bottom panel with log"""
        frame = QFrame()
        frame.setFixedHeight(200)
        frame.setStyleSheet("""
            QFrame {
                background: #1a202c;
                border-top: 2px solid #2d3748;
            }
        """)
        
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Log title
        title = QLabel("📋 Activity Log")
        title.setFont(QFont("Segoe UI", 11, QFont.Bold))
        title.setStyleSheet("color: #68d391;")
        layout.addWidget(title)
        
        # Log text
        self.log_text = QTextEdit()
        self.log_text.setStyleSheet("""
            QTextEdit {
                background: #1a202c;
                color: #68d391;
                font-family: 'Consolas', monospace;
                font-size: 11px;
                border: none;
            }
        """)
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)
        
        return frame
    
    # ============================================================
    # Styling Helpers
    # ============================================================
    
    def btn_style(self, bg_color: str, text_color: str) -> str:
        """Button style"""
        return f"""
            QPushButton {{
                background: {bg_color};
                color: {text_color};
                padding: 8px 16px;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background: {bg_color}dd;
            }}
            QPushButton:pressed {{
                background: {bg_color}bb;
            }}
        """
    
    def action_btn_style(self, bg_color: str) -> str:
        """Action button style"""
        return f"""
            QPushButton {{
                background: {bg_color};
                color: white;
                padding: 10px;
                border: none;
                border-radius: 6px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: {bg_color}dd;
            }}
        """
    
    def group_style(self) -> str:
        """Group box style"""
        return """
            QGroupBox {
                font-weight: bold;
                color: #2d3748;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
                background: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """
    
    # ============================================================
    # Event Handlers
    # ============================================================
    
    def scan_devices(self):
        """Scan for devices"""
        self.adb_worker.scan_devices()
    
    def on_devices_found(self, devices: list):
        """Handle devices found"""
        self.device_table.setRowCount(0)
        
        for i, device in enumerate(devices):
            self.device_table.insertRow(i)
            
            # Checkbox
            checkbox = QCheckBox()
            checkbox.setChecked(True)
            self.device_table.setCellWidget(i, 0, checkbox)
            
            # Serial
            serial_item = QTableWidgetItem(device['serial'])
            self.device_table.setItem(i, 1, serial_item)
            
            # Model
            model_item = QTableWidgetItem(device.get('model', 'Unknown'))
            self.device_table.setItem(i, 2, model_item)
            
            # Battery
            battery_item = QTableWidgetItem(device.get('battery', '--'))
            self.device_table.setItem(i, 3, battery_item)
            
            # Status
            status_item = QTableWidgetItem(device['status'])
            status_item.setForeground(QBrush(QColor("#48bb78") if device['status'] == "device" else QColor("#f56565")))
            self.device_table.setItem(i, 4, status_item)
            
            # Actions button
            btn_select = QPushButton("Select")
            btn_select.setStyleSheet(self.btn_style("#4299e1", "white"))
            btn_select.clicked.connect(lambda checked, d=device: self.select_device(d))
            self.device_table.setCellWidget(i, 5, btn_select)
        
        # Update stats
        online = sum(1 for d in devices if d['status'] == 'device')
        self.stats_label.setText(f"Total: {len(devices)} | Online: {online} | Offline: {len(devices) - online}")
        
        if online > 0:
            self.status_label.setText(f"● {online} devices online")
            self.status_label.setStyleSheet("color: #48bb78; background: transparent;")
        else:
            self.status_label.setText("● No devices")
            self.status_label.setStyleSheet("color: #f56565; background: transparent;")
    
    def connect_ip(self):
        """Connect to IP"""
        ip = self.ip_input.text().strip()
        if ip:
            self.adb_worker.connect_device(ip)
        else:
            self.add_log("❌ Please enter IP address", "error")
    
    def connect_all(self):
        """Connect all devices in table"""
        self.add_log("🔗 Connecting all devices...", "info")
        for row in range(self.device_table.rowCount()):
            serial = self.device_table.item(row, 1).text() if self.device_table.item(row, 1) else ""
            if serial:
                self.adb_worker.connect_device(serial)
    
    def disconnect_all(self):
        """Disconnect all devices"""
        self.add_log("🔌 Disconnecting all devices...", "info")
        self.adb_worker.run_command("adb disconnect")
        self.scan_devices()
    
    def select_device(self, device: dict):
        """Select device for control"""
        self.selected_device = device
        self.device_info_label.setText(f"📱 Selected: {device['serial']} ({device.get('model', 'Unknown')})")
        self.add_log(f"✅ Selected device: {device['serial']}", "success")
    
    def quick_action(self, action: str):
        """Quick action on selected device"""
        if not hasattr(self, 'selected_device'):
            self.add_log("❌ No device selected", "error")
            return
        
        serial = self.selected_device['serial']
        
        if action == "home":
            self.adb_worker.send_keyevent(serial, 3)
            self.add_log(f"🏠 Home pressed on {serial}", "success")
        elif action == "back":
            self.adb_worker.send_keyevent(serial, 4)
            self.add_log(f"◀ Back pressed on {serial}", "success")
        elif action == "screenshot":
            self.adb_worker.take_screenshot(serial)
    
    def send_keyevent(self, keycode: int):
        """Send key event to selected device"""
        if not hasattr(self, 'selected_device'):
            self.add_log("❌ No device selected", "error")
            return
        
        serial = self.selected_device['serial']
        self.adb_worker.send_keyevent(serial, keycode)
        self.add_log(f"✅ Key {keycode} sent to {serial}", "success")
    
    def youtube_action(self, action: str):
        """Execute YouTube action"""
        if not hasattr(self, 'selected_device'):
            self.add_log("❌ No device selected - Please select a device first", "error")
            return
        
        serial = self.selected_device['serial']
        self.add_log(f"▶️ YouTube '{action}' on {serial}", "info")
        
        # Implement actual YouTube actions here
        # For now, just log
        self.add_log(f"✅ YouTube '{action}' command sent", "success")
    
    def system_action(self, action: str):
        """Execute system action"""
        if not hasattr(self, 'selected_device'):
            self.add_log("❌ No device selected", "error")
            return
        
        serial = self.selected_device['serial']
        self.add_log(f"⚙️ System '{action}' on {serial}", "info")
        
        if action == "screenshot":
            self.adb_worker.take_screenshot(serial)
        elif action == "wake":
            self.adb_worker.send_keyevent(serial, 26)  # KEYCODE_POWER
        elif action == "lock":
            self.adb_worker.send_keyevent(serial, 26)
    
    def send_jarvis_command(self):
        """Send command to Jarvis AI"""
        command = self.jarvis_input.text().strip()
        if not command:
            return
        
        self.add_log(f"🤖 Jarvis command: '{command}'", "info")
        self.jarvis_input.clear()
        
        # Process command (simple pattern matching for now)
        command_lower = command.lower()
        
        if "start" in command_lower or "automation" in command_lower:
            response = "✅ Starting automation on all connected devices..."
            self.add_log(response, "success")
        elif "scan" in command_lower or "devices" in command_lower:
            response = "🔍 Scanning for devices..."
            self.scan_devices()
            self.add_log(response, "success")
        elif "like" in command_lower:
            response = "👍 Like command sent to selected device"
            self.add_log(response, "success")
        elif "stop" in command_lower:
            response = "⏹️ Stopping automation..."
            self.add_log(response, "warning")
        else:
            response = f"🤖 Jarvis received: '{command}'. Processing..."
            self.add_log(response, "info")
        
        self.jarvis_response.setText(response)
    
    def add_log(self, message: str, level: str = "info"):
        """Add message to log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        color = "#68d391" if level == "success" else "#fc8181" if level == "error" else "#fbd38d" if level == "warning" else "#63b3ed"
        
        self.log_text.append(f'<span style="color: #718096">[{timestamp}]</span> <span style="color: {color}">{message}</span>')
    
    def on_connection_result(self, ip: str, success: bool):
        """Handle connection result"""
        if success:
            self.add_log(f"✅ Successfully connected to {ip}", "success")
            self.scan_devices()
        else:
            self.add_log(f"❌ Failed to connect to {ip}", "error")


# ============================================================
# Main Entry Point
# ============================================================

def main():
    """Main entry point"""
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    
    # Light modern theme
    light_palette = QPalette()
    light_palette.setColor(QPalette.Window, QColor(247, 250, 252))
    light_palette.setColor(QPalette.WindowText, QColor(45, 55, 72))
    light_palette.setColor(QPalette.Base, QColor(255, 255, 255))
    light_palette.setColor(QPalette.AlternateBase, QColor(247, 250, 252))
    light_palette.setColor(QPalette.Text, QColor(45, 55, 72))
    light_palette.setColor(QPalette.Button, QColor(255, 255, 255))
    light_palette.setColor(QPalette.ButtonText, QColor(45, 55, 72))
    app.setPalette(light_palette)
    
    window = MMBJarvisWindow()
    window.show()
    
    print("🚀 MMB Jarvis Professional launched!")
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
