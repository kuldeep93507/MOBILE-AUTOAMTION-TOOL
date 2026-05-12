"""
MMB Mobile Tool - UI PREVIEW ONLY (layout mock; buttons are non-functional).

For the real app use: python main.py
Or double-click: run_mmb.bat (sets UTF-8 on Windows).
"""

import sys
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTextEdit, QTableWidget, QTableWidgetItem,
    QLineEdit, QGroupBox, QHeaderView, QSpinBox, QCheckBox,
    QComboBox, QTabWidget, QScrollArea, QFrame, QTimeEdit
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QColor


class MMBMobileToolUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MMB Mobile Tool v3.0 - UI PREVIEW (Buttons Won't Work)")
        self.setGeometry(100, 100, 1400, 900)
        self.setStyleSheet("QMainWindow { background: #1e1e1e; }")
        
        self._build_ui()
    
    def _build_ui(self):
        """Main UI Structure"""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Left: Tabs (70%)
        tabs = self._create_tabs()
        main_layout.addWidget(tabs, 70)
        
        # Right: Log Panel (30%)
        log_panel = self._create_log_panel()
        main_layout.addWidget(log_panel, 30)
    
    def _create_tabs(self):
        """Create all 8 tabs"""
        tabs = QTabWidget()
        tabs.setFont(QFont("Arial", 10))
        tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 2px solid #333;
                background: #1e1e1e;
            }
            QTabBar::tab {
                background: #2d2d2d;
                color: #ccc;
                padding: 12px 20px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: #0d47a1;
                color: white;
                font-weight: bold;
            }
        """)
        
        # Tab 1: PHONES
        tabs.addTab(self._tab_phones(), "[PHONES] Devices")
        
        # Tab 2: YOUTUBE
        tabs.addTab(self._tab_youtube(), "[YOUTUBE] Automation")
        
        # Tab 3: WEBSITE
        tabs.addTab(self._tab_website(), "[WEBSITE] AdSense")
        
        # Tab 4: PROXY
        tabs.addTab(self._tab_proxy(), "[PROXY] SmartProxy")
        
        # Tab 5: TIMEZONE
        tabs.addTab(self._tab_timezone(), "[TIMEZONE] Sync")
        
        # Tab 6: HUMAN
        tabs.addTab(self._tab_human(), "[HUMAN] Behavior")
        
        # Tab 7: SCHEDULE
        tabs.addTab(self._tab_schedule(), "[SCHEDULE] Timer")
        
        # Tab 8: TOOLS
        tabs.addTab(self._tab_tools(), "[TOOLS] Utilities")
        
        return tabs
    
    def _tab_phones(self):
        """Tab 1: Device Management"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Header
        header = QLabel("📱 Device Management")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #2196F3; padding: 12px; background: #1a2332; border-radius: 8px;")
        layout.addWidget(header)
        
        # Buttons
        btn_row = QHBoxLayout()
        btn_scan = QPushButton("🔍 Scan Devices")
        btn_scan.setMinimumHeight(45)
        btn_scan.setFont(QFont("Arial", 11, QFont.Bold))
        btn_scan.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_scan)
        
        btn_refresh = QPushButton("🔄 Refresh")
        btn_refresh.setMinimumHeight(45)
        btn_refresh.setStyleSheet("background: #607D8B; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_refresh)
        
        btn_connect = QPushButton("🔌 Connect")
        btn_connect.setMinimumHeight(45)
        btn_connect.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_connect)
        
        layout.addLayout(btn_row)

        # Device lock/unlock quick actions
        lock_row = QHBoxLayout()
        btn_lock = QPushButton("🔒 Lock Device")
        btn_lock.setMinimumHeight(42)
        btn_lock.setStyleSheet("background: #5D4037; color: white; border: none; border-radius: 6px;")
        lock_row.addWidget(btn_lock)

        btn_unlock = QPushButton("🔓 Unlock Device")
        btn_unlock.setMinimumHeight(42)
        btn_unlock.setStyleSheet("background: #00897B; color: white; border: none; border-radius: 6px;")
        lock_row.addWidget(btn_unlock)

        layout.addLayout(lock_row)
        
        # Device table
        table = QTableWidget()
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(["Device Name", "Serial", "Status", "IP", "Google Login"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setMinimumHeight(250)
        table.setStyleSheet("""
            QTableWidget {
                background: #1a1a2e;
                color: white;
                border: 1px solid #333;
            }
            QHeaderView::section {
                background: #0d47a1;
                color: white;
                padding: 10px;
                font-weight: bold;
            }
        """)
        layout.addWidget(table)
        
        # SAFE MODE
        safe_frame = QFrame()
        safe_frame.setStyleSheet("background: #2d2d2d; border-radius: 8px; padding: 12px;")
        safe_layout = QHBoxLayout(safe_frame)
        safe_check = QCheckBox("🛡 SAFE MODE (One-click: Proxy + Timezone + Human)")
        safe_check.setFont(QFont("Arial", 11, QFont.Bold))
        safe_check.setStyleSheet("color: #FFC107;")
        safe_layout.addWidget(safe_check)
        layout.addWidget(safe_frame)
        
        # MAKE ADB PERMANENT
        btn_permanent = QPushButton("🔒 MAKE ADB PERMANENT (Wireless Forever)")
        btn_permanent.setMinimumHeight(50)
        btn_permanent.setFont(QFont("Arial", 12, QFont.Bold))
        btn_permanent.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #FF5722, stop:1 #FF9800);
                color: white;
                border: none;
                border-radius: 8px;
            }
        """)
        layout.addWidget(btn_permanent)
        
        # Info
        info = QLabel("💡 Connect phone via USB first, then click 'MAKE ADB PERMANENT'. After that, USB cable not needed!")
        info.setWordWrap(True)
        info.setStyleSheet("color: #FFC107; padding: 10px; background: #2a2a1a; border-radius: 6px;")
        layout.addWidget(info)
        
        layout.addStretch()
        return widget
    
    def _tab_youtube(self):
        """Tab 2: YouTube Automation"""
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none;")
        
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(14)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Dashboard
        dash = QFrame()
        dash.setStyleSheet("background: #2d2d2d; border-radius: 8px; padding: 12px;")
        dash_layout = QHBoxLayout(dash)
        dash_layout.addWidget(QLabel("🟢 Ready"))
        dash_layout.addWidget(QLabel("|"))
        dash_layout.addWidget(QLabel("Videos: 0"))
        dash_layout.addWidget(QLabel("|"))
        dash_layout.addWidget(QLabel("IP: -"))
        layout.addWidget(dash)
        
        # SECTION A: Search & Play
        sec_a = QGroupBox("SECTION A: Search & Play")
        sec_a.setFont(QFont("Arial", 12, QFont.Bold))
        sec_a_layout = QVBoxLayout(sec_a)
        
        kw_row = QHBoxLayout()
        kw_row.addWidget(QLabel("Keyword:"))
        kw_input = QLineEdit()
        kw_input.setPlaceholderText("e.g., lofi music")
        kw_input.setMinimumHeight(38)
        kw_row.addWidget(kw_input)
        sec_a_layout.addLayout(kw_row)
        
        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("URL (optional):"))
        url_input = QLineEdit()
        url_input.setPlaceholderText("https://youtu.be/...")
        url_input.setMinimumHeight(38)
        url_row.addWidget(url_input)
        sec_a_layout.addLayout(url_row)
        
        btn_row = QHBoxLayout()
        btn_search = QPushButton("🔍 Search & Play")
        btn_search.setMinimumHeight(45)
        btn_search.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_search)
        
        btn_play = QPushButton("▶ Play First Result")
        btn_play.setMinimumHeight(45)
        btn_play.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_play)
        
        sec_a_layout.addLayout(btn_row)
        layout.addWidget(sec_a)
        
        # SECTION B: Video Actions
        sec_b = QGroupBox("SECTION B: Video Actions")
        sec_b.setFont(QFont("Arial", 12, QFont.Bold))
        sec_b_layout = QVBoxLayout(sec_b)
        
        action_row1 = QHBoxLayout()
        btn_like = QPushButton("👍 Like")
        btn_like.setMinimumHeight(42)
        btn_like.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        action_row1.addWidget(btn_like)
        
        btn_dislike = QPushButton("👎 Dislike")
        btn_dislike.setMinimumHeight(42)
        btn_dislike.setStyleSheet("background: #F44336; color: white; border: none; border-radius: 6px;")
        action_row1.addWidget(btn_dislike)
        
        btn_sub = QPushButton("🔔 Subscribe")
        btn_sub.setMinimumHeight(42)
        btn_sub.setStyleSheet("background: #FF5722; color: white; border: none; border-radius: 6px;")
        action_row1.addWidget(btn_sub)
        
        btn_bell = QPushButton("🔕 Bell")
        btn_bell.setMinimumHeight(42)
        btn_bell.setStyleSheet("background: #FF9800; color: white; border: none; border-radius: 6px;")
        action_row1.addWidget(btn_bell)
        
        sec_b_layout.addLayout(action_row1)
        
        comment_row = QHBoxLayout()
        comment_row.addWidget(QLabel("Comment:"))
        comment_input = QLineEdit()
        comment_input.setPlaceholderText("Nice video!")
        comment_input.setMinimumHeight(38)
        comment_row.addWidget(comment_input)
        sec_b_layout.addLayout(comment_row)
        
        btn_comment = QPushButton("💬 Post Comment")
        btn_comment.setMinimumHeight(42)
        btn_comment.setStyleSheet("background: #9C27B0; color: white; border: none; border-radius: 6px;")
        sec_b_layout.addWidget(btn_comment)
        
        btn_quality = QPushButton("📺 Set 144p Quality")
        btn_quality.setMinimumHeight(42)
        btn_quality.setStyleSheet("background: #607D8B; color: white; border: none; border-radius: 6px;")
        sec_b_layout.addWidget(btn_quality)
        
        layout.addWidget(sec_b)
        
        # SECTION C: Quick Run
        sec_c = QGroupBox("SECTION C: Quick Run")
        sec_c.setFont(QFont("Arial", 12, QFont.Bold))
        sec_c_layout = QVBoxLayout(sec_c)
        
        btn_quick = QPushButton("▶ Run: Search + Play + Like + Subscribe")
        btn_quick.setMinimumHeight(50)
        btn_quick.setFont(QFont("Arial", 12, QFont.Bold))
        btn_quick.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #FF5722, stop:1 #FF9800);
                color: white;
                border: none;
                border-radius: 8px;
            }
        """)
        sec_c_layout.addWidget(btn_quick)
        
        layout.addWidget(sec_c)
        
        layout.addStretch()
        scroll.setWidget(content)
        
        main_layout = QVBoxLayout(widget)
        main_layout.addWidget(scroll)
        return widget
    
    def _tab_website(self):
        """Tab 3: Website Automation"""
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none;")
        
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(14)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # SECTION A: Single Website
        sec_a = QGroupBox("SECTION A: Single Website")
        sec_a.setFont(QFont("Arial", 12, QFont.Bold))
        sec_a_layout = QVBoxLayout(sec_a)
        
        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("URL:"))
        url_input = QLineEdit()
        url_input.setPlaceholderText("https://example.com")
        url_input.setMinimumHeight(38)
        url_row.addWidget(url_input)
        sec_a_layout.addLayout(url_row)
        
        dwell_row = QHBoxLayout()
        dwell_row.addWidget(QLabel("Dwell Time:"))
        dwell_combo = QComboBox()
        dwell_combo.addItems(["30 seconds", "60 seconds", "90 seconds", "120 seconds"])
        dwell_combo.setMinimumHeight(38)
        dwell_row.addWidget(dwell_combo)
        sec_a_layout.addLayout(dwell_row)
        
        btn_open = QPushButton("🌐 Open Website")
        btn_open.setMinimumHeight(45)
        btn_open.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        sec_a_layout.addWidget(btn_open)
        
        layout.addWidget(sec_a)
        
        # SECTION B: Google Search + Visit
        sec_b = QGroupBox("SECTION B: Google Search + Visit")
        sec_b.setFont(QFont("Arial", 12, QFont.Bold))
        sec_b_layout = QVBoxLayout(sec_b)
        
        kw_row = QHBoxLayout()
        kw_row.addWidget(QLabel("Keyword:"))
        kw_input = QLineEdit()
        kw_input.setPlaceholderText("e.g., best shoes")
        kw_input.setMinimumHeight(38)
        kw_row.addWidget(kw_input)
        sec_b_layout.addLayout(kw_row)
        
        domain_row = QHBoxLayout()
        domain_row.addWidget(QLabel("Domain:"))
        domain_input = QLineEdit()
        domain_input.setPlaceholderText("example.com")
        domain_input.setMinimumHeight(38)
        domain_row.addWidget(domain_input)
        sec_b_layout.addLayout(domain_row)
        
        btn_search = QPushButton("🔍 Search & Visit")
        btn_search.setMinimumHeight(45)
        btn_search.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        sec_b_layout.addWidget(btn_search)
        
        layout.addWidget(sec_b)
        
        # SECTION C: Bulk Run
        sec_c = QGroupBox("SECTION C: Bulk Run")
        sec_c.setFont(QFont("Arial", 12, QFont.Bold))
        sec_c_layout = QVBoxLayout(sec_c)
        
        sec_c_layout.addWidget(QLabel("Websites (one per line):"))
        websites_edit = QTextEdit()
        websites_edit.setMinimumHeight(100)
        websites_edit.setPlaceholderText("https://site1.com\nhttps://site2.com")
        sec_c_layout.addWidget(websites_edit)
        
        sec_c_layout.addWidget(QLabel("Keywords (one per line):"))
        keywords_edit = QTextEdit()
        keywords_edit.setMinimumHeight(100)
        keywords_edit.setPlaceholderText("keyword 1\nkeyword 2")
        sec_c_layout.addWidget(keywords_edit)
        
        cache_check = QCheckBox("☑ Clear Cache After Each Session")
        cache_check.setFont(QFont("Arial", 10))
        sec_c_layout.addWidget(cache_check)
        
        btn_bulk = QPushButton("▶ Run All")
        btn_bulk.setMinimumHeight(50)
        btn_bulk.setFont(QFont("Arial", 12, QFont.Bold))
        btn_bulk.setStyleSheet("background: #FF5722; color: white; border: none; border-radius: 8px;")
        sec_c_layout.addWidget(btn_bulk)
        
        layout.addWidget(sec_c)
        
        layout.addStretch()
        scroll.setWidget(content)
        
        main_layout = QVBoxLayout(widget)
        main_layout.addWidget(scroll)
        return widget
    
    def _tab_proxy(self):
        """Tab 4: SmartProxy"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Header
        header = QLabel("🌐 SmartProxy Setup")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #2196F3; padding: 12px; background: #1a2332; border-radius: 8px;")
        layout.addWidget(header)
        
        # Proxy Config
        config_frame = QFrame()
        config_frame.setStyleSheet("background: #2d2d2d; border-radius: 8px; padding: 15px;")
        config_layout = QVBoxLayout(config_frame)
        
        config_layout.addWidget(QLabel("<b>Server:</b> us.smartproxy.net"))
        config_layout.addWidget(QLabel("<b>Port:</b> 3121"))
        
        user_row = QHBoxLayout()
        user_row.addWidget(QLabel("User:"))
        user_input = QLineEdit()
        user_input.setPlaceholderText("smart-pwgbkxcy3lyi_area-US...")
        user_input.setMinimumHeight(38)
        user_row.addWidget(user_input)
        config_layout.addLayout(user_row)
        
        pass_row = QHBoxLayout()
        pass_row.addWidget(QLabel("Pass:"))
        pass_input = QLineEdit()
        pass_input.setPlaceholderText("xEdCpOSFn3nd4ixu")
        pass_input.setEchoMode(QLineEdit.Password)
        pass_input.setMinimumHeight(38)
        pass_row.addWidget(pass_input)
        config_layout.addLayout(pass_row)
        
        layout.addWidget(config_frame)
        
        # Rotate button
        btn_rotate = QPushButton("🔄 ROTATE PROXY ON ALL PHONES")
        btn_rotate.setMinimumHeight(55)
        btn_rotate.setFont(QFont("Arial", 13, QFont.Bold))
        btn_rotate.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                border: none;
                border-radius: 8px;
            }
        """)
        layout.addWidget(btn_rotate)
        
        # Status table
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Phone", "Status", "Session", "IP"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setMinimumHeight(200)
        table.setStyleSheet("""
            QTableWidget {
                background: #1a1a2e;
                color: white;
                border: 1px solid #333;
            }
            QHeaderView::section {
                background: #0d47a1;
                color: white;
                padding: 10px;
                font-weight: bold;
            }
        """)
        layout.addWidget(table)
        
        # Log
        log = QTextEdit()
        log.setReadOnly(True)
        log.setMinimumHeight(150)
        log.setPlaceholderText("Proxy rotation log will appear here...")
        log.setStyleSheet("background: #0a0a0a; color: #4CAF50; border: 1px solid #333;")
        layout.addWidget(log)
        
        return widget
    
    def _tab_timezone(self):
        """Tab 5: Timezone Sync"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Header
        header = QLabel("🕐 Timezone Sync")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #2196F3; padding: 12px; background: #1a2332; border-radius: 8px;")
        layout.addWidget(header)
        
        # Info
        info = QFrame()
        info.setStyleSheet("background: #2a2a1a; border-radius: 8px; padding: 15px;")
        info_layout = QVBoxLayout(info)
        
        info_layout.addWidget(QLabel("<b style='color: #FFC107;'>⚠️ Why This Is Important</b>"))
        info_layout.addWidget(QLabel("If IP is New York but time is India, Google will DETECT automation!"))
        info_layout.addWidget(QLabel(""))
        info_layout.addWidget(QLabel("This feature auto-syncs:"))
        info_layout.addWidget(QLabel("1. Detects proxy IP location"))
        info_layout.addWidget(QLabel("2. Sets matching timezone"))
        info_layout.addWidget(QLabel("3. Sets GPS coordinates"))
        info_layout.addWidget(QLabel("4. Disables auto-time"))
        
        layout.addWidget(info)
        
        # Auto sync button
        btn_auto = QPushButton("⚡ AUTO SYNC - Match Timezone with Proxy IP")
        btn_auto.setMinimumHeight(50)
        btn_auto.setFont(QFont("Arial", 12, QFont.Bold))
        btn_auto.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 8px;")
        layout.addWidget(btn_auto)
        
        # Manual selection
        manual_frame = QGroupBox("Manual Timezone Selection")
        manual_frame.setFont(QFont("Arial", 12, QFont.Bold))
        manual_layout = QVBoxLayout(manual_frame)
        
        device_row = QHBoxLayout()
        device_row.addWidget(QLabel("Device:"))
        device_combo = QComboBox()
        device_combo.setMinimumHeight(38)
        device_row.addWidget(device_combo)
        manual_layout.addLayout(device_row)
        
        tz_row = QHBoxLayout()
        tz_row.addWidget(QLabel("Timezone:"))
        tz_combo = QComboBox()
        tz_combo.addItems([
            "America/New_York (US Eastern)",
            "America/Chicago (US Central)",
            "America/Los_Angeles (US Pacific)",
            "Europe/London (UK)",
            "Europe/Berlin (Germany)",
            "Asia/Kolkata (India)"
        ])
        tz_combo.setMinimumHeight(38)
        tz_row.addWidget(tz_combo)
        manual_layout.addLayout(tz_row)
        
        btn_apply = QPushButton("✅ APPLY - Set Selected Timezone")
        btn_apply.setMinimumHeight(45)
        btn_apply.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        manual_layout.addWidget(btn_apply)
        
        layout.addWidget(manual_frame)
        
        layout.addStretch()
        return widget
    
    def _tab_human(self):
        """Tab 6: Human Behavior"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Header
        header = QLabel("👁 Warmup & Human Behavior")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #2196F3; padding: 12px; background: #1a2332; border-radius: 8px;")
        layout.addWidget(header)
        
        # SECTION A: Warmup
        sec_a = QGroupBox("SECTION A: YouTube Warmup")
        sec_a.setFont(QFont("Arial", 12, QFont.Bold))
        sec_a_layout = QVBoxLayout(sec_a)
        
        duration_row = QHBoxLayout()
        duration_row.addWidget(QLabel("Duration:"))
        duration_spin = QSpinBox()
        duration_spin.setRange(10, 300)
        duration_spin.setValue(30)
        duration_spin.setMinimumHeight(38)
        duration_row.addWidget(duration_spin)
        duration_row.addWidget(QLabel("seconds"))
        duration_row.addStretch()
        sec_a_layout.addLayout(duration_row)
        
        btn_warmup = QPushButton("▶ Start Warmup")
        btn_warmup.setMinimumHeight(45)
        btn_warmup.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        sec_a_layout.addWidget(btn_warmup)
        
        layout.addWidget(sec_a)
        
        # SECTION B: Human Behavior
        sec_b = QGroupBox("SECTION B: Human-Like Behavior")
        sec_b.setFont(QFont("Arial", 12, QFont.Bold))
        sec_b_layout = QVBoxLayout(sec_b)
        
        max_duration_row = QHBoxLayout()
        max_duration_row.addWidget(QLabel("Max Duration:"))
        max_spin = QSpinBox()
        max_spin.setRange(10, 600)
        max_spin.setValue(60)
        max_spin.setMinimumHeight(38)
        max_duration_row.addWidget(max_spin)
        max_duration_row.addWidget(QLabel("seconds"))
        max_duration_row.addStretch()
        sec_b_layout.addLayout(max_duration_row)
        
        typing_check = QCheckBox("☑ Human Typing (character-by-character with random delays)")
        typing_check.setFont(QFont("Arial", 10))
        typing_check.setChecked(True)
        sec_b_layout.addWidget(typing_check)
        
        btn_row = QHBoxLayout()
        btn_start = QPushButton("▶ Start Human Behavior")
        btn_start.setMinimumHeight(45)
        btn_start.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_start)
        
        btn_stop = QPushButton("⏹ Stop")
        btn_stop.setMinimumHeight(45)
        btn_stop.setStyleSheet("background: #F44336; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_stop)
        
        sec_b_layout.addLayout(btn_row)
        
        layout.addWidget(sec_b)
        
        layout.addStretch()
        return widget
    
    def _tab_schedule(self):
        """Tab 7: Schedule"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # Header
        header = QLabel("⏰ Schedule")
        header.setFont(QFont("Arial", 16, QFont.Bold))
        header.setStyleSheet("color: #2196F3; padding: 12px; background: #1a2332; border-radius: 8px;")
        layout.addWidget(header)
        
        # Task config
        task_row = QHBoxLayout()
        task_row.addWidget(QLabel("Task Type:"))
        task_combo = QComboBox()
        task_combo.addItems(["YouTube Session", "Website Visit", "Human Behavior"])
        task_combo.setMinimumHeight(38)
        task_row.addWidget(task_combo)
        layout.addLayout(task_row)
        
        kw_row = QHBoxLayout()
        kw_row.addWidget(QLabel("Keyword:"))
        kw_input = QLineEdit()
        kw_input.setPlaceholderText("e.g., lofi music")
        kw_input.setMinimumHeight(38)
        kw_row.addWidget(kw_input)
        layout.addLayout(kw_row)
        
        # Time
        time_row = QHBoxLayout()
        time_row.addWidget(QLabel("Time (24-hour):"))
        time_edit = QTimeEdit()
        time_edit.setDisplayFormat("HH:mm")
        time_edit.setMinimumHeight(38)
        time_row.addWidget(time_edit)
        time_row.addWidget(QLabel("(Example: 14:30 = 2:30 PM)"))
        time_row.addStretch()
        layout.addLayout(time_row)
        
        # Days
        days_frame = QFrame()
        days_frame.setStyleSheet("background: #2d2d2d; border-radius: 8px; padding: 10px;")
        days_layout = QHBoxLayout(days_frame)
        days_layout.addWidget(QLabel("Repeat:"))
        for day in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
            check = QCheckBox(day)
            check.setStyleSheet("color: white;")
            days_layout.addWidget(check)
        layout.addWidget(days_frame)
        
        # Add button
        btn_add = QPushButton("➕ Add Schedule")
        btn_add.setMinimumHeight(45)
        btn_add.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        layout.addWidget(btn_add)
        
        # Schedule table
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Time", "Type", "Keyword", "Days"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setMinimumHeight(200)
        table.setStyleSheet("""
            QTableWidget {
                background: #1a1a2e;
                color: white;
                border: 1px solid #333;
            }
            QHeaderView::section {
                background: #0d47a1;
                color: white;
                padding: 10px;
                font-weight: bold;
            }
        """)
        layout.addWidget(table)
        
        # Control buttons
        btn_row = QHBoxLayout()
        btn_start = QPushButton("▶ Start Scheduler")
        btn_start.setMinimumHeight(45)
        btn_start.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_start)
        
        btn_stop = QPushButton("⏹ Stop Scheduler")
        btn_stop.setMinimumHeight(45)
        btn_stop.setStyleSheet("background: #F44336; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_stop)
        
        layout.addLayout(btn_row)
        
        layout.addStretch()
        return widget
    
    def _tab_tools(self):
        """Tab 8: Tools"""
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none;")
        
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(14)
        layout.setContentsMargins(12, 12, 12, 12)
        
        # SECTION A: Screenshot
        sec_a = QGroupBox("SECTION A: Screenshot Capture")
        sec_a.setFont(QFont("Arial", 12, QFont.Bold))
        sec_a_layout = QVBoxLayout(sec_a)
        
        device_row = QHBoxLayout()
        device_row.addWidget(QLabel("Device:"))
        device_combo = QComboBox()
        device_combo.setMinimumHeight(38)
        device_row.addWidget(device_combo)
        sec_a_layout.addLayout(device_row)
        
        btn_row = QHBoxLayout()
        btn_refresh = QPushButton("🔄 Refresh")
        btn_refresh.setMinimumHeight(42)
        btn_refresh.setStyleSheet("background: #607D8B; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_refresh)
        
        btn_screenshot = QPushButton("📸 Take Screenshot")
        btn_screenshot.setMinimumHeight(42)
        btn_screenshot.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        btn_row.addWidget(btn_screenshot)
        
        sec_a_layout.addLayout(btn_row)
        layout.addWidget(sec_a)
        
        # SECTION B: Screen Viewer
        sec_b = QGroupBox("SECTION B: Screen Viewer")
        sec_b.setFont(QFont("Arial", 12, QFont.Bold))
        sec_b_layout = QVBoxLayout(sec_b)
        
        device_row2 = QHBoxLayout()
        device_row2.addWidget(QLabel("Device:"))
        device_combo2 = QComboBox()
        device_combo2.setMinimumHeight(38)
        device_row2.addWidget(device_combo2)
        sec_b_layout.addLayout(device_row2)
        
        btn_scrcpy = QPushButton("📺 Start Screen Viewer (scrcpy)")
        btn_scrcpy.setMinimumHeight(45)
        btn_scrcpy.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        sec_b_layout.addWidget(btn_scrcpy)
        
        layout.addWidget(sec_b)
        
        # SECTION C: APK Installer
        sec_c = QGroupBox("SECTION C: APK Installer")
        sec_c.setFont(QFont("Arial", 12, QFont.Bold))
        sec_c_layout = QVBoxLayout(sec_c)
        
        apk_row = QHBoxLayout()
        apk_row.addWidget(QLabel("APK Path:"))
        apk_input = QLineEdit()
        apk_input.setPlaceholderText("C:\\apps\\myapp.apk")
        apk_input.setMinimumHeight(38)
        apk_row.addWidget(apk_input)
        sec_c_layout.addLayout(apk_row)
        
        btn_install = QPushButton("📦 Install APK")
        btn_install.setMinimumHeight(45)
        btn_install.setStyleSheet("background: #9C27B0; color: white; border: none; border-radius: 6px;")
        sec_c_layout.addWidget(btn_install)
        
        layout.addWidget(sec_c)
        
        # SECTION D: Mock Location
        sec_d = QGroupBox("SECTION D: Mock Location")
        sec_d.setFont(QFont("Arial", 12, QFont.Bold))
        sec_d_layout = QVBoxLayout(sec_d)
        
        loc_row1 = QHBoxLayout()
        btn_us = QPushButton("🇺🇸 US - New York")
        btn_us.setMinimumHeight(42)
        btn_us.setStyleSheet("background: #4CAF50; color: white; border: none; border-radius: 6px;")
        loc_row1.addWidget(btn_us)
        
        btn_uk = QPushButton("🇬🇧 UK - London")
        btn_uk.setMinimumHeight(42)
        btn_uk.setStyleSheet("background: #2196F3; color: white; border: none; border-radius: 6px;")
        loc_row1.addWidget(btn_uk)
        
        sec_d_layout.addLayout(loc_row1)
        
        loc_row2 = QHBoxLayout()
        btn_ca = QPushButton("🇨🇦 Canada - Toronto")
        btn_ca.setMinimumHeight(42)
        btn_ca.setStyleSheet("background: #FF5722; color: white; border: none; border-radius: 6px;")
        loc_row2.addWidget(btn_ca)
        
        btn_de = QPushButton("🇩🇪 Germany - Berlin")
        btn_de.setMinimumHeight(42)
        btn_de.setStyleSheet("background: #FF9800; color: white; border: none; border-radius: 6px;")
        loc_row2.addWidget(btn_de)
        
        sec_d_layout.addLayout(loc_row2)
        
        layout.addWidget(sec_d)
        
        # SECTION E: System Settings
        sec_e = QGroupBox("SECTION E: System Settings")
        sec_e.setFont(QFont("Arial", 12, QFont.Bold))
        sec_e_layout = QVBoxLayout(sec_e)
        
        brightness_row = QHBoxLayout()
        brightness_row.addWidget(QLabel("Brightness:"))
        brightness_slider = QSpinBox()
        brightness_slider.setRange(0, 100)
        brightness_slider.setValue(50)
        brightness_row.addWidget(brightness_slider)
        brightness_row.addWidget(QLabel("%"))
        brightness_row.addStretch()
        sec_e_layout.addLayout(brightness_row)
        
        timeout_row = QHBoxLayout()
        timeout_row.addWidget(QLabel("Screen Timeout:"))
        timeout_combo = QComboBox()
        timeout_combo.addItems(["1 minute", "5 minutes", "10 minutes", "Never"])
        timeout_combo.setMinimumHeight(38)
        timeout_row.addWidget(timeout_combo)
        timeout_row.addStretch()
        sec_e_layout.addLayout(timeout_row)
        
        btn_apply = QPushButton("⚙️ Apply Settings")
        btn_apply.setMinimumHeight(45)
        btn_apply.setStyleSheet("background: #607D8B; color: white; border: none; border-radius: 6px;")
        sec_e_layout.addWidget(btn_apply)
        
        layout.addWidget(sec_e)
        
        # Clear Cache
        btn_cache = QPushButton("🧹 Clear Cache (YouTube + Chrome)")
        btn_cache.setMinimumHeight(50)
        btn_cache.setFont(QFont("Arial", 12, QFont.Bold))
        btn_cache.setStyleSheet("background: #FF5722; color: white; border: none; border-radius: 8px;")
        layout.addWidget(btn_cache)
        
        layout.addStretch()
        scroll.setWidget(content)
        
        main_layout = QVBoxLayout(widget)
        main_layout.addWidget(scroll)
        return widget
    
    def _create_log_panel(self):
        """Right-side log panel"""
        widget = QWidget()
        widget.setMaximumWidth(400)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)
        
        # Header
        header = QLabel("📝 Activity Log")
        header.setFont(QFont("Arial", 12, QFont.Bold))
        header.setStyleSheet("color: #4CAF50; padding: 8px; background: #2d2d2d; border-radius: 6px;")
        layout.addWidget(header)
        
        # Log text
        log = QTextEdit()
        log.setReadOnly(True)
        log.setFont(QFont("Consolas", 9))
        log.setStyleSheet("""
            QTextEdit {
                background: #0a0a0a;
                color: #4CAF50;
                border: 1px solid #333;
                border-radius: 6px;
                padding: 8px;
            }
        """)
        log.append("[UI PREVIEW] This is just a visual mockup")
        log.append("[UI PREVIEW] Buttons won't work yet")
        log.append("[UI PREVIEW] Check the layout and tell me if changes needed")
        layout.addWidget(log)
        
        # Clear button
        btn_clear = QPushButton("🗑 Clear Log")
        btn_clear.setMinimumHeight(35)
        btn_clear.setStyleSheet("background: #C62828; color: white; border: none; border-radius: 4px;")
        layout.addWidget(btn_clear)
        
        return widget


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MMBMobileToolUI()
    window.show()
    sys.exit(app.exec_())
