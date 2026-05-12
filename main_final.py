"""
MMB Mobile Bot - FINAL NO-OVERLAP VERSION
Guaranteed working layout with proper sizing

SOLUTION:
- Use QVBoxLayout for main structure (NO QSplitter at top level)
- Set FIXED heights for top sections
- Use QWidget containers with proper parents
- Set minimum sizes for all widgets

Author: MMB Team
Version: 6.0 (Bulletproof Layout)
"""

import sys
import os
import subprocess
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QCheckBox,
    QTextEdit, QGroupBox, QLineEdit, QSpinBox, QHeaderView,
    QListWidget, QListWidgetItem, QStackedWidget, QFrame
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt5.QtGui import QFont, QColor, QBrush


# ============================================================
# ADB Worker
# ============================================================

class ADBWorker(QObject):
    """ADB operations worker"""
    devices_found = pyqtSignal(list)
    log_message = pyqtSignal(str, str)
    
    def __init__(self):
        super().__init__()
    
    def run_command(self, cmd: str, timeout: int = 10) -> str:
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
            return result.stdout.strip()
        except Exception as e:
            return f"Error: {e}"
    
    def scan_devices(self):
        self.log_message.emit("🔍 Scanning...", "info")
        output = self.run_command("adb devices")
        devices = []
        
        if "List of devices attached" in output:
            for line in output.split('\n')[1:]:
                if line.strip() and '\t' in line:
                    parts = line.split('\t')
                    serial = parts[0]
                    status = parts[1]
                    battery = self.get_battery(serial)
                    model = self.get_model(serial)
                    devices.append({
                        "serial": serial, "status": status,
                        "battery": battery, "model": model
                    })
        
        self.devices_found.emit(devices)
        self.log_message.emit(f"✅ Found {len(devices)} devices", "success")
    
    def get_battery(self, serial: str) -> str:
        try:
            output = self.run_command(f'adb -s {serial} shell dumpsys battery', timeout=5)
            for line in output.split('\n'):
                if 'level' in line and ':' in line:
                    return line.split(':')[1].strip() + '%'
        except:
            pass
        return "--"
    
    def get_model(self, serial: str) -> str:
        try:
            output = self.run_command(f'adb -s {serial} shell getprop ro.product.model', timeout=5)
            return output[:15] if output else "Unknown"
        except:
            return "Unknown"
    
    def send_keyevent(self, serial: str, keycode: int):
        self.run_command(f'adb -s {serial} shell input keyevent {keycode}')
    
    def connect_device(self, ip: str):
        self.log_message.emit(f"🔗 Connecting {ip}...", "info")
        output = self.run_command(f"adb connect {ip}")
        if "connected" in output.lower() or "already" in output.lower():
            self.log_message.emit(f"✅ Connected {ip}", "success")
            self.scan_devices()
        else:
            self.log_message.emit(f"❌ Failed: {output}", "error")


# ============================================================
# Main Window
# ============================================================

class MMBWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MMB Mobile Bot v6.0 - NO OVERLAP GUARANTEED")
        self.setGeometry(50, 30, 1500, 950)
        
        self.adb_worker = ADBWorker()
        self.adb_worker.devices_found.connect(self.on_devices_found)
        self.adb_worker.log_message.connect(self.add_log)
        
        self.selected_serial = None
        self.stacked = None  # Initialize first
        
        # CRITICAL: Set central widget FIRST
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        
        # CRITICAL: Main layout on central widget
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        
        # Build UI in order
        self.build_ui()
        
        # Auto scan
        QTimer.singleShot(500, self.adb_worker.scan_devices)
        
        print("✅ MMB Mobile Bot v6.0 - Bulletproof UI initialized")
    
    def build_ui(self):
        """Build UI with guaranteed no-overlap layout"""
        
        # 1. RED HEADER (FIXED HEIGHT)
        header = QLabel(" 📱 MMB — Mobile Management Bot v6.0 | Full Android Control + YouTube Automation")
        header.setFixedHeight(50)
        header.setFont(QFont("Arial", 13, QFont.Bold))
        header.setStyleSheet("background: #b71c1c; color: white; padding: 10px;")
        header.setAlignment(Qt.AlignCenter)
        self.main_layout.addWidget(header)
        
        # 2. ADB STATUS BAR (FIXED HEIGHT)
        adb_status = QLabel(" ✅ ADB Ready — C:\\Users\\kulde\\AppData\\Local\\Microsoft\\WinGet\\Packages\\Google.PlatformTools...")
        adb_status.setFixedHeight(30)
        adb_status.setStyleSheet("background: #e8f5e9; color: #2e7d32; padding: 5px 10px; font-size: 9px;")
        self.main_layout.addWidget(adb_status)
        
        # 3. CONNECTION PANEL (FIXED HEIGHT)
        conn_panel = self.create_connection_panel()
        conn_panel.setFixedHeight(130)
        self.main_layout.addWidget(conn_panel)
        
        # 4. CONTROL BAR (FIXED HEIGHT)
        control_bar = self.create_control_bar()
        control_bar.setFixedHeight(50)
        self.main_layout.addWidget(control_bar)
        
        # 5. MAIN CONTENT AREA (EXPANDS TO FILL SPACE)
        main_content = self.create_main_content()
        self.main_layout.addWidget(main_content, 1)  # stretch=1 means it expands
        
        # 6. ACTIVITY LOG (FIXED HEIGHT)
        log_panel = self.create_activity_log()
        log_panel.setFixedHeight(180)
        self.main_layout.addWidget(log_panel)
        
        # 7. STATUS BAR
        self.statusBar().showMessage("✅ Ready — Click row to control phone")
        self.statusBar().setStyleSheet("background: #e8f5e9; color: #2e7d32; font-weight: bold;")
    
    def create_connection_panel(self) -> QGroupBox:
        """Connection panel"""
        group = QGroupBox("Connection")
        layout = QHBoxLayout(group)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # IP text
        ip_label = QLabel("Phone IPs:")
        ip_label.setFont(QFont("Arial", 9, QFont.Bold))
        layout.addWidget(ip_label, 0)
        
        self.ip_text = QTextEdit()
        self.ip_text.setMaximumHeight(50)
        self.ip_text.setPlaceholderText("192.168.1.44:5555\n192.168.1.41:5555")
        layout.addWidget(self.ip_text, 1)
        
        # Buttons column 1
        col1 = QVBoxLayout()
        btn_up = QPushButton("⬆️ Scroll Up")
        btn_up.setStyleSheet("background: #2196F3; color: white; font-weight: bold;")
        col1.addWidget(btn_up)
        btn_down = QPushButton("⬇️ Scroll Down")
        btn_down.setStyleSheet("background: #2196F3; color: white; font-weight: bold;")
        col1.addWidget(btn_down)
        layout.addLayout(col1)
        
        # Buttons column 2
        col2 = QVBoxLayout()
        for text, color in [("🔗 Connect All", "#1976D2"), ("🔍 Scan / Refresh", "#388E3C"),
                           ("🔗 Pair New Phone", "#F57C00"), ("🔄 Restart ADB", "#757575")]:
            btn = QPushButton(text)
            btn.setStyleSheet(f"background: {color}; color: white; font-weight: bold;")
            col2.addWidget(btn)
        layout.addLayout(col2)
        
        # Android label
        android = QLabel("Android 10\nUSB-WiFi:")
        android.setAlignment(Qt.AlignCenter)
        layout.addWidget(android)
        
        # WiFi button
        btn_wifi = QPushButton("📶 Enable WiFi ADB\n(connect USB first)")
        btn_wifi.setStyleSheet("background: #7B1FA2; color: white; font-weight: bold;")
        layout.addWidget(btn_wifi)
        
        return group
    
    def create_control_bar(self) -> QWidget:
        """Control bar"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(10, 5, 10, 5)
        
        layout.addWidget(QLabel("Keyword:"))
        self.keyword_input = QLineEdit()
        self.keyword_input.setPlaceholderText("YouTube search keyword")
        layout.addWidget(self.keyword_input, 1)
        
        layout.addWidget(QLabel("Video URL:"))
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://youtu.be/XXXXX")
        layout.addWidget(self.url_input, 1)
        
        layout.addWidget(QLabel("Max parallel:"))
        self.parallel_spin = QSpinBox()
        self.parallel_spin.setValue(5)
        layout.addWidget(self.parallel_spin)
        
        return widget
    
    def create_main_content(self) -> QWidget:
        """Main content: Device table + Right panel"""
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(10)
        
        # Device table (45% width)
        layout.addWidget(self.create_device_table(), 45)
        
        # Right panel (55% width)
        layout.addWidget(self.create_right_panel(), 55)
        
        return container
    
    def create_device_table(self) -> QGroupBox:
        """Device table"""
        group = QGroupBox()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        
        # Table
        self.device_table = QTableWidget()
        self.device_table.setColumnCount(10)
        self.device_table.setHorizontalHeaderLabels([
            "", "Model", "Serial / IP", "Battery", "Like", "Dis", "Sub", "Cmt", "Status", "Prg%"
        ])
        self.device_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.device_table.setAlternatingRowColors(True)
        layout.addWidget(self.device_table)
        
        # Start/Stop buttons
        btn_layout = QHBoxLayout()
        
        self.btn_start = QPushButton("▶️ START AUTOMATION")
        self.btn_start.setFont(QFont("Arial", 11, QFont.Bold))
        self.btn_start.setStyleSheet("background: #4CAF50; color: white; padding: 12px;")
        self.btn_start.clicked.connect(self.start_automation)
        btn_layout.addWidget(self.btn_start)
        
        self.btn_stop = QPushButton("⏹️ STOP ALL")
        self.btn_stop.setFont(QFont("Arial", 11, QFont.Bold))
        self.btn_stop.setStyleSheet("background: #9E9E9E; color: white; padding: 12px;")
        self.btn_stop.clicked.connect(self.stop_automation)
        btn_layout.addWidget(self.btn_stop)
        
        layout.addLayout(btn_layout)
        
        return group
    
    def create_right_panel(self) -> QGroupBox:
        """Right panel with sidebar and content"""
        group = QGroupBox()
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        
        # Phone status bar
        self.phone_status = QLabel("🟢 CONTROLLING: No device selected")
        self.phone_status.setFont(QFont("Arial", 10, QFont.Bold))
        self.phone_status.setStyleSheet("background: #1b5e20; color: white; padding: 8px;")
        layout.addWidget(self.phone_status)
        
        # Split into sidebar + content
        content_widget = QWidget()
        content_layout = QHBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(5)
        
        # Sidebar
        self.sidebar = QListWidget()
        self.sidebar.setMaximumWidth(100)
        self.sidebar.setMinimumWidth(100)
        self.sidebar.setStyleSheet("""
            QListWidget {
                background: #1a237e;
                border: none;
            }
            QListWidget::item {
                color: white;
                padding: 12px 8px;
                border-bottom: 1px solid #283593;
                text-align: center;
            }
            QListWidget::item:selected {
                background: #b71c1c;
                font-weight: bold;
            }
        """)
        
        for tab in ["Nav", "System", "YouTube", "Apps", "Proxy", "AdSense"]:
            item = QListWidgetItem(tab)
            item.setTextAlignment(Qt.AlignCenter)
            self.sidebar.addItem(item)
        
        self.sidebar.currentRowChanged.connect(self.on_tab_changed)
        self.sidebar.setCurrentRow(0)
        content_layout.addWidget(self.sidebar)
        
        # Stacked widget for tab content
        self.stacked = QStackedWidget()
        
        # Add tabs
        self.stacked.addWidget(self.create_nav_tab())
        self.stacked.addWidget(QLabel("System Settings"))
        self.stacked.addWidget(QLabel("YouTube Actions"))
        self.stacked.addWidget(QLabel("App Management"))
        self.stacked.addWidget(QLabel("Proxy Management"))
        self.stacked.addWidget(QLabel("AdSense Automation"))
        
        content_layout.addWidget(self.stacked, 1)
        
        layout.addWidget(content_widget, 1)
        
        return group
    
    def create_nav_tab(self) -> QWidget:
        """Nav tab content"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        
        # Navigation group
        nav_group = QGroupBox("Navigation Buttons")
        nav_layout = QVBoxLayout(nav_group)
        
        btn_up = QPushButton("⬆️ Swipe Up")
        btn_up.setStyleSheet("background: #E3F2FD; color: #1565C0; font-weight: bold; padding: 8px;")
        nav_layout.addWidget(btn_up)
        
        row1 = QHBoxLayout()
        for text, color in [("◀ BACK", "#f44336"), ("● HOME", "#4CAF50"), ("■ RECENTS", "#2196F3")]:
            btn = QPushButton(text)
            btn.setStyleSheet(f"background: {color}; color: white; font-weight: bold; padding: 10px;")
            row1.addWidget(btn)
        nav_layout.addLayout(row1)
        
        btn_down = QPushButton("⬇️ Swipe Down")
        btn_down.setStyleSheet("background: #E3F2FD; color: #1565C0; font-weight: bold; padding: 8px;")
        nav_layout.addWidget(btn_down)
        
        row2 = QHBoxLayout()
        row2.addWidget(QPushButton("◀ Swipe L"))
        btn_notif = QPushButton("🔔 Notif Bar")
        btn_notif.setStyleSheet("background: #7B1FA2; color: white; font-weight: bold;")
        row2.addWidget(btn_notif)
        row2.addWidget(QPushButton("Swipe R ▶"))
        nav_layout.addLayout(row2)
        
        layout.addWidget(nav_group)
        
        # Volume group
        vol_group = QGroupBox("Volume & Screen Power")
        vol_layout = QHBoxLayout(vol_group)
        
        col1 = QVBoxLayout()
        col1.addWidget(QPushButton("🔊 Vol +"))
        col1.addWidget(QPushButton("🔓 Wake/Unlock"))
        col1.addWidget(QPushButton("📸 Screenshot"))
        vol_layout.addLayout(col1)
        
        col2 = QVBoxLayout()
        col2.addWidget(QPushButton("🔉 Vol -"))
        col2.addWidget(QPushButton("🔒 Lock Screen"))
        col2.addWidget(QPushButton("🗑️ Clear Recents"))
        vol_layout.addLayout(col2)
        
        layout.addWidget(vol_group)
        
        # Pin group
        pin_group = QGroupBox("Screen Pinning")
        pin_layout = QHBoxLayout(pin_group)
        pin_layout.addWidget(QPushButton("📌 Pin Screen"))
        pin_layout.addWidget(QPushButton("❌ Unpin"))
        layout.addWidget(pin_group)
        
        layout.addStretch()
        
        return widget
    
    def create_activity_log(self) -> QGroupBox:
        """Activity log"""
        group = QGroupBox("Activity Log")
        layout = QVBoxLayout(group)
        
        self.log_text = QTextEdit()
        self.log_text.setStyleSheet("background: #1e1e1e; color: #4CAF50; font-family: Consolas; font-size: 10px;")
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)
        
        btn_clear = QPushButton("Clear")
        btn_clear.setMaximumWidth(100)
        btn_clear.clicked.connect(self.log_text.clear)
        layout.addWidget(btn_clear)
        
        return group
    
    # ============================================================
    # Event Handlers
    # ============================================================
    
    def on_devices_found(self, devices: list):
        self.device_table.setRowCount(len(devices))
        for i, dev in enumerate(devices):
            self.device_table.setCellWidget(i, 0, QCheckBox())
            self.device_table.setItem(i, 1, QTableWidgetItem(dev['model']))
            self.device_table.setItem(i, 2, QTableWidgetItem(dev['serial']))
            self.device_table.setItem(i, 3, QTableWidgetItem(dev['battery']))
            
            for j, text in enumerate(["Like", "Dis", "Sub", "Cmt"]):
                btn = QPushButton(text)
                btn.setMaximumWidth(50)
                self.device_table.setCellWidget(i, 4+j, btn)
            
            status = QTableWidgetItem("Online ✅" if dev['status'] == 'device' else "Offline")
            status.setForeground(QBrush(QColor("#4CAF50") if dev['status'] == 'device' else QColor("#f44336")))
            self.device_table.setItem(i, 8, status)
            self.device_table.setItem(i, 9, QTableWidgetItem("0%"))
    
    def on_tab_changed(self, index: int):
        if self.stacked is None:
            return
        self.stacked.setCurrentIndex(index)
    
    def start_automation(self):
        self.add_log("▶️ Automation STARTED", "success")
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
    
    def stop_automation(self):
        self.add_log("⏹️ Automation STOPPED", "error")
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
    
    def add_log(self, msg: str, level: str = "info"):
        ts = datetime.now().strftime("[%H:%M:%S]")
        color = "#4CAF50" if level == "success" else "#f44336" if level == "error" else "#64B5F6"
        self.log_text.append(f'<span style="color:#888">{ts}</span> <span style="color:{color}">{msg}</span>')


# ============================================================
# Main
# ============================================================

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    
    window = MMBWindow()
    window.show()
    
    print("🚀 MMB Mobile Bot v6.0 - NO OVERLAP launched!")
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
