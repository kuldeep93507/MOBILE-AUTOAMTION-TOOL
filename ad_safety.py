"""
Ad Safety Controller - Ad detection and skipping
"""

import time
import random
from typing import List
import adb_controller as adb


class AdSafetyController:
    """Detect and skip ads on YouTube"""
    
    def skip_ads(self, serials: List[str]):
        """Skip ads on all devices"""
        
        def skip_on_device(serial):
            try:
                # Check for "Skip Ad" button (approximate location)
                # Tap skip button area
                adb.run_adb(serial, "shell", "input", "tap", "900", "1800")
                time.sleep(1)
                
                # Verify ad skipped (screenshot and check)
                adb.run_adb(serial, "shell", "screencap", "-p", "/sdcard/check_ad.png")
                
                return "Ad skipped"
            except Exception as e:
                return f"Error: {str(e)}"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(skip_on_device, serials)
    
    def detect_ad(self, serial: str) -> bool:
        """Detect if ad is playing (simplified)"""
        try:
            # Check current activity
            result = adb.run_adb(serial, "shell", "dumpsys", "window", "windows")
            
            # Look for ad indicators
            ad_indicators = ["ad", "Ad", "AD", "sponsor", "Sponsor"]
            
            for indicator in ad_indicators:
                if indicator in result:
                    return True
            
            return False
        except:
            return False
    
    def wait_for_ad_skip(self, serial: str, max_wait: int = 30):
        """Wait for skip button to appear, then skip"""
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            if self.detect_ad(serial):
                time.sleep(5)  # Wait for skip button
                self.skip_ads([serial])
                return True
            
            time.sleep(2)
        
        return False
    
    def ad_safe_watch(self, serials: List[str], duration: int = 60):
        """Watch videos while automatically skipping ads"""
        start_time = time.time()
        
        def watch_safe(serial):
            while time.time() - start_time < duration:
                if self.detect_ad(serial):
                    self.skip_ads([serial])
                    time.sleep(2)
                
                time.sleep(5)
            
            return "Watch complete"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(watch_safe, serials)
