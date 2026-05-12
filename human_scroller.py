"""
Human Scroller - Human-like scrolling with Bezier curves
"""

import time
import random
import math
from typing import List
import adb_controller as adb


class HumanScroller:
    """Human-like scrolling using Bezier curves"""
    
    def human_scroll(self, serials: List[str], duration: int = 30, speed: str = "medium"):
        """Scroll naturally using Bezier curves"""
        
        if speed == "slow":
            min_delay, max_delay = 0.5, 1.5
        elif speed == "fast":
            min_delay, max_delay = 0.1, 0.3
        else:  # medium
            min_delay, max_delay = 0.2, 0.8
        
        def scroll_on_device(serial):
            start_time = time.time()
            
            while time.time() - start_time < duration:
                # Random start Y position
                start_x = random.randint(400, 600)
                start_y = random.randint(1400, 1600)
                
                # Random end Y position
                end_x = random.randint(400, 600)
                end_y = random.randint(400, 700)
                
                # Generate Bezier curve points
                points = self._bezier_curve(start_x, start_y, end_x, end_y, num_points=10)
                
                # Execute scroll
                adb.run_adb(serial, "shell", "input", "swipe", 
                           str(points[0][0]), str(points[0][1]),
                           str(points[-1][0]), str(points[-1][1]))
                
                # Random delay
                time.sleep(random.uniform(min_delay, max_delay))
            
            return "Scroll complete"
        
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(scroll_on_device, serials)
    
    def _bezier_curve(self, x0, y0, x1, y1, num_points=10):
        """Generate Bezier curve points for natural movement"""
        # Control points (add randomness for natural feel)
        cx = (x0 + x1) / 2 + random.randint(-50, 50)
        cy = min(y0, y1) - random.randint(50, 150)
        
        points = []
        for i in range(num_points):
            t = i / (num_points - 1)
            
            # Quadratic Bezier formula
            x = int((1-t)**2 * x0 + 2*(1-t)*t * cx + t**2 * x1)
            y = int((1-t)**2 * y0 + 2*(1-t)*t * cy + t**2 * y1)
            
            points.append((x, y))
        
        return points
    
    def natural_tap(self, serial: str, x: int, y: int):
        """Tap with slight random offset (human-like)"""
        offset_x = random.randint(-5, 5)
        offset_y = random.randint(-5, 5)
        
        adb.run_adb(serial, "shell", "input", "tap", 
                   str(x + offset_x), str(y + offset_y))
        time.sleep(random.uniform(0.3, 0.8))
    
    def natural_swipe(self, serial: str, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300):
        """Swipe with Bezier curve"""
        points = self._bezier_curve(x1, y1, x2, y2, num_points=5)
        
        # Multi-segment swipe
        for i in range(len(points) - 1):
            adb.run_adb(serial, "shell", "input", "swipe",
                       str(points[i][0]), str(points[i][1]),
                       str(points[i+1][0]), str(points[i+1][1]),
                       str(duration_ms // len(points)))
            time.sleep(random.uniform(0.05, 0.15))
