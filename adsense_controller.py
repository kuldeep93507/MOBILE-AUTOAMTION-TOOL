"""
AdSense Controller - Website traffic automation
"""

import time
import random
from typing import List
from concurrent.futures import ThreadPoolExecutor

import adb_controller as adb


class AdSenseController:
    """AdSense website traffic controller"""
    
    def __init__(self):
        self.visited_urls = set()  # Track visited URLs to prevent duplicates
        self.chrome_pkg = "com.android.chrome"
    
    def run_traffic(self, serials: List[str], websites: List[str], duration: int = 30):
        """Drive traffic to websites"""
        
        def visit_websites(serial):
            for website in websites:
                try:
                    # Check for duplicate prevention
                    if website in self.visited_urls:
                        continue
                    
                    # Open Chrome
                    adb.run_adb(serial, "shell", "monkey", "-p", self.chrome_pkg, 
                               "-c", "android.intent.category.LAUNCHER", "1")
                    time.sleep(3)
                    
                    # Open URL
                    adb.run_adb(serial, "shell", "am", "start", "-a", 
                               "android.intent.action.VIEW", "-d", website)
                    time.sleep(5)
                    
                    # Natural scrolling
                    for _ in range(random.randint(3, 8)):
                        scroll_amount = random.randint(300, 600)
                        adb.run_adb(serial, "shell", "input", "swipe",
                                   "540", "1500", "540", str(1500 - scroll_amount))
                        time.sleep(random.uniform(1.0, 3.0))
                    
                    # Stay on page for duration
                    time.sleep(duration)
                    
                    # Click floating buttons if enabled
                    self._click_floating_buttons(serial)
                    
                    # Mark as visited
                    self.visited_urls.add(website)
                    
                except Exception as e:
                    print(f"Error visiting {website}: {str(e)}")
            
            return "Traffic complete"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(visit_websites, serials)
    
    def _click_floating_buttons(self, serial: str):
        """Click floating action buttons on website"""
        # Approximate coordinates for common floating button positions
        floating_buttons = [
            (950, 1700),  # Bottom right
            (100, 1700),  # Bottom left
            (540, 900),   # Center
        ]
        
        # Click 1-2 random floating buttons
        num_clicks = random.randint(1, 2)
        for _ in range(num_clicks):
            x, y = random.choice(floating_buttons)
            adb.run_adb(serial, "shell", "input", "tap", str(x), str(y))
            time.sleep(random.uniform(0.5, 1.5))
    
    def clear_history(self):
        """Clear visited URL history"""
        self.visited_urls.clear()
    
    def get_visited_count(self) -> int:
        """Get number of unique URLs visited"""
        return len(self.visited_urls)
