"""
Mobile Dialogs - Common dialog boxes for mobile bot
"""

from PyQt5.QtWidgets import (
    QMessageBox, QInputDialog, QFileDialog, QDialog,
    QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QDialogButtonBox
)
from PyQt5.QtCore import Qt


class MobileDialogs:
    """Common dialog helpers"""
    
    @staticmethod
    def show_info(parent, title: str, message: str):
        """Show information message"""
        QMessageBox.information(parent, title, message)
    
    @staticmethod
    def show_warning(parent, title: str, message: str):
        """Show warning message"""
        QMessageBox.warning(parent, title, message)
    
    @staticmethod
    def show_error(parent, title: str, message: str):
        """Show error message"""
        QMessageBox.critical(parent, title, message)
    
    @staticmethod
    def show_question(parent, title: str, message: str) -> bool:
        """Show yes/no question"""
        reply = QMessageBox.question(
            parent, title, message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        return reply == QMessageBox.Yes
    
    @staticmethod
    def get_text(parent, title: str, label: str, default: str = "") -> tuple:
        """Get text input from user"""
        return QInputDialog.getText(parent, title, label, text=default)
    
    @staticmethod
    def get_integer(parent, title: str, label: str, default: int = 0, 
                   min_val: int = 0, max_val: int = 9999) -> tuple:
        """Get integer input from user"""
        return QInputDialog.getInt(parent, title, label, default, min_val, max_val)
    
    @staticmethod
    def get_file_open(parent, title: str = "Open File", 
                     filter: str = "All Files (*)") -> tuple:
        """Open file dialog"""
        return QFileDialog.getOpenFileName(parent, title, "", filter)
    
    @staticmethod
    def get_file_save(parent, title: str = "Save File",
                     filter: str = "All Files (*)") -> tuple:
        """Save file dialog"""
        return QFileDialog.getSaveFileName(parent, title, "", filter)
    
    @staticmethod
    def get_folder(parent, title: str = "Select Folder") -> str:
        """Select folder dialog"""
        return QFileDialog.getExistingDirectory(parent, title)
    
    @staticmethod
    def show_progress_dialog(parent, title: str, message: str):
        """Show progress dialog (modeless)"""
        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.setModal(False)
        
        layout = QVBoxLayout(dialog)
        
        label = QLabel(message)
        layout.addWidget(label)
        
        # Add cancel button
        button_box = QDialogButtonBox(QDialogButtonBox.Cancel)
        button_box.rejected.connect(dialog.close)
        layout.addWidget(button_box)
        
        dialog.show()
        return dialog
    
    @staticmethod
    def show_multi_line_input(parent, title: str, label: str, 
                             placeholder: str = "", text: str = "") -> tuple:
        """Show multi-line text input dialog"""
        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(400)
        dialog.setMinimumHeight(300)
        
        layout = QVBoxLayout(dialog)
        
        # Label
        if label:
            layout.addWidget(QLabel(label))
        
        # Text edit
        text_edit = QTextEdit()
        text_edit.setPlaceholderText(placeholder)
        text_edit.setText(text)
        layout.addWidget(text_edit)
        
        # Buttons
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)
        
        if dialog.exec_() == QDialog.Accepted:
            return text_edit.toPlainText(), True
        else:
            return "", False
    
    @staticmethod
    def confirm_action(parent, action: str, target: str) -> bool:
        """Confirm destructive action"""
        return MobileDialogs.show_question(
            parent,
            "Confirm Action",
            f"Are you sure you want to {action}?\n\nTarget: {target}"
        )
    
    @staticmethod
    def show_device_info(parent, serial: str, info: dict):
        """Show device information dialog"""
        dialog = QDialog(parent)
        dialog.setWindowTitle(f"Device Info: {serial}")
        dialog.setMinimumWidth(400)
        
        layout = QVBoxLayout(dialog)
        
        # Info text
        info_text = f"<b>Serial:</b> {serial}<br>"
        for key, value in info.items():
            info_text += f"<b>{key}:</b> {value}<br>"
        
        info_label = QLabel(info_text)
        info_label.setTextFormat(Qt.RichText)
        layout.addWidget(info_label)
        
        # Close button
        button_box = QDialogButtonBox(QDialogButtonBox.Close)
        button_box.rejected.connect(dialog.close)
        layout.addWidget(button_box)
        
        dialog.exec_()
