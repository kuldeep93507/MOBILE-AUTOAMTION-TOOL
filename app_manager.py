"""
App Manager - App installation, uninstallation, and launch
"""

import time
import os
from typing import List
from concurrent.futures import ThreadPoolExecutor

import adb_controller as adb


class AppManager:
    """Mobile app management controller"""
    
    def open_app(self, serials: List[str], package_name: str):
        """Open app by package name"""
        
        def open_on_device(serial):
            try:
                adb.run_adb(serial, "shell", "monkey", "-p", package_name,
                           "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(2)
                return f"Opened {package_name}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(open_on_device, serials)
    
    def install_apk(self, serials: List[str], apk_path: str):
        """Install APK on devices"""
        
        if not os.path.exists(apk_path):
            print(f"APK not found: {apk_path}")
            return
        
        def install_on_device(serial):
            try:
                adb.run_adb(serial, "install", "-r", apk_path)
                return f"Installed: {os.path.basename(apk_path)}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(install_on_device, serials)
    
    def uninstall_app(self, serials: List[str], package_name: str):
        """Uninstall app from devices"""
        
        def uninstall_on_device(serial):
            try:
                adb.run_adb(serial, "uninstall", package_name)
                return f"Uninstalled: {package_name}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(uninstall_on_device, serials)
    
    def open_url(self, serials: List[str], url: str):
        """Open URL in browser"""
        
        def open_on_device(serial):
            try:
                adb.run_adb(serial, "shell", "am", "start", "-a",
                           "android.intent.action.VIEW", "-d", url)
                time.sleep(3)
                return f"Opened: {url}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(open_on_device, serials)
    
    def google_search(self, serials: List[str], query: str):
        """Perform Google search"""
        
        def search_on_device(serial):
            try:
                search_url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
                adb.run_adb(serial, "shell", "am", "start", "-a",
                           "android.intent.action.VIEW", "-d", search_url)
                time.sleep(3)
                return f"Searched: {query}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(search_on_device, serials)
    
    def list_installed_apps(self, serial: str) -> List[str]:
        """List all installed apps"""
        try:
            result = adb.run_adb(serial, "shell", "pm", "list", "packages")
            packages = [line.replace("package:", "") for line in result.strip().split('\n') if line]
            return packages
        except Exception as e:
            print(f"Error listing apps: {str(e)}")
            return []
    
    def clear_app_data(self, serials: List[str], package_name: str):
        """Clear app data"""
        
        def clear_on_device(serial):
            try:
                adb.run_adb(serial, "shell", "pm", "clear", package_name)
                return f"Cleared: {package_name}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(clear_on_device, serials)
    
    def force_stop_app(self, serials: List[str], package_name: str):
        """Force stop app"""
        
        def stop_on_device(serial):
            try:
                adb.run_adb(serial, "shell", "am", "force-stop", package_name)
                return f"Stopped: {package_name}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(stop_on_device, serials)
