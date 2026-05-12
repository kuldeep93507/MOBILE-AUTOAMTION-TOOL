"""
YouTube Mobile Bot - Complete YouTube Automation
"""

import time
import random
import re
from typing import List, Optional
from concurrent.futures import ThreadPoolExecutor

import adb_controller as adb


class YouTubeMobileBot:
    """YouTube automation controller for mobile devices"""
    
    def __init__(self):
        self.youtube_pkg = "com.google.android.youtube"
        self.running = False

    def _parallel_run(self, serials: List[str], fn, max_workers: int = 3):
        workers = max(1, min(max_workers, len(serials) if serials else 1))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            list(executor.map(fn, serials))

    def _wm_size(self, serial: str):
        try:
            out = adb.run_adb(serial, "shell", "wm", "size")
            m = re.search(r"(\\d+)x(\\d+)", out or "")
            if m:
                return int(m.group(1)), int(m.group(2))
        except Exception:
            pass
        return 1080, 2340

    def _tap_rel(self, serial: str, xr: float, yr: float):
        w, h = self._wm_size(serial)
        x = max(1, min(w - 1, int(w * xr)))
        y = max(1, min(h - 1, int(h * yr)))
        adb.run_adb(serial, "shell", "input", "tap", str(x), str(y))

    def _prepare_video_actions_area(self, serial: str):
        # Ensure watch page controls become visible.
        self._tap_rel(serial, 0.50, 0.45)  # toggle player chrome once
        time.sleep(0.4)
        # Bring action row into view (between player and comments).
        adb.run_adb(serial, "shell", "input", "swipe", "540", "1650", "540", "1200")
        time.sleep(0.7)
    
    def search_and_watch(self, serials: List[str], keyword: str):
        """Search YouTube and watch video"""
        self.running = True
        
        def search_on_device(serial):
            try:
                # Open YouTube
                adb.run_adb(serial, "shell", "monkey", "-p", self.youtube_pkg, "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(3)
                
                # Click search icon (coordinates may vary by device)
                adb.run_adb(serial, "shell", "input", "tap", "900", "120")
                time.sleep(1)
                
                # Type keyword
                adb.run_adb(serial, "shell", "input", "text", keyword.replace(" ", "%s"))
                time.sleep(2)
                
                # Press Enter
                adb.run_adb(serial, "shell", "input", "keyevent", "KEYCODE_ENTER")
                time.sleep(3)
                
                # Click first video (approximate coordinates)
                adb.run_adb(serial, "shell", "input", "tap", "540", "400")
                time.sleep(5)
                
                # Watch for random duration (30-120 seconds)
                watch_time = random.randint(30, 120)
                time.sleep(watch_time)
                
                return f"Watched for {watch_time}s"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(search_on_device, s): s for s in serials}
            for future in futures:
                future.result()
        
        self.running = False
    
    def like_video(self, serials: List[str]):
        """Like current video"""
        def like_on_device(serial):
            try:
                self._prepare_video_actions_area(serial)
                # Try common like button zones (left side of action row).
                for xr, yr in [(0.18, 0.73), (0.22, 0.76), (0.16, 0.70)]:
                    self._tap_rel(serial, xr, yr)
                    time.sleep(0.35)
                time.sleep(1)
                return "Liked"
            except Exception as e:
                return f"Error: {str(e)}"
        
        self._parallel_run(serials, like_on_device)
    
    def dislike_video(self, serials: List[str]):
        """Dislike current video"""
        def dislike_on_device(serial):
            try:
                self._prepare_video_actions_area(serial)
                # Dislike button usually next to like.
                for xr, yr in [(0.30, 0.73), (0.34, 0.76), (0.28, 0.70)]:
                    self._tap_rel(serial, xr, yr)
                    time.sleep(0.35)
                time.sleep(1)
                return "Disliked"
            except Exception as e:
                return f"Error: {str(e)}"
        
        self._parallel_run(serials, dislike_on_device)
    
    def subscribe(self, serials: List[str]):
        """Subscribe to channel"""
        def subscribe_on_device(serial):
            try:
                self._prepare_video_actions_area(serial)
                # Subscribe is typically right-side in action strip/channel row.
                for xr, yr in [(0.79, 0.73), (0.74, 0.76), (0.84, 0.70)]:
                    self._tap_rel(serial, xr, yr)
                    time.sleep(0.45)
                time.sleep(1)
                return "Subscribed"
            except Exception as e:
                return f"Error: {str(e)}"
        
        self._parallel_run(serials, subscribe_on_device)

    def enable_bell(self, serials: List[str], mode: str = "all"):
        """Enable channel bell notification after subscribe."""
        mode = (mode or "all").strip().lower()

        def bell_on_device(serial):
            try:
                self._prepare_video_actions_area(serial)
                # Tap likely bell position near subscribe area.
                for xr, yr in [(0.90, 0.73), (0.86, 0.76), (0.93, 0.70)]:
                    self._tap_rel(serial, xr, yr)
                    time.sleep(0.45)
                # If popup appears, choose mode option.
                if mode == "all":
                    self._tap_rel(serial, 0.50, 0.72)
                elif mode == "personalized":
                    self._tap_rel(serial, 0.50, 0.64)
                else:
                    self._tap_rel(serial, 0.50, 0.56)
                time.sleep(0.4)
                return "Bell set"
            except Exception as e:
                return f"Error: {str(e)}"

        self._parallel_run(serials, bell_on_device)
    
    def comment_on_video(self, serials: List[str], comment: str):
        """Comment on current video"""
        def comment_on_device(serial):
            try:
                # Scroll down to comments
                adb.run_adb(serial, "shell", "input", "swipe", "540", "1500", "540", "500")
                time.sleep(2)
                
                # Tap comment box
                adb.run_adb(serial, "shell", "input", "tap", "400", "1700")
                time.sleep(1)
                
                # Type comment
                adb.run_adb(serial, "shell", "input", "text", comment.replace(" ", "%s"))
                time.sleep(1)
                
                # Tap send
                adb.run_adb(serial, "shell", "input", "tap", "1000", "100")
                time.sleep(2)
                
                return "Commented"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(comment_on_device, serials)
    
    def search_youtube(self, serials: List[str], keyword: str):
        """Search YouTube (alias for search_and_watch)"""
        self.search_and_watch(serials, keyword)
    
    def force_quality(self, serials: List[str], quality: str = "144p"):
        """Force video quality"""
        def force_on_device(serial):
            try:
                # Tap 3-dot menu
                adb.run_adb(serial, "shell", "input", "tap", "1000", "120")
                time.sleep(1)
                
                # Tap "Quality" (approximate)
                adb.run_adb(serial, "shell", "input", "tap", "600", "800")
                time.sleep(1)
                
                # Select quality (144p option)
                if quality == "144p":
                    adb.run_adb(serial, "shell", "input", "tap", "600", "1200")
                
                time.sleep(2)
                return f"Quality set to {quality}"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(force_on_device, serials)
    
    def check_notifications(self, serials: List[str]):
        """Check YouTube notifications"""
        def check_on_device(serial):
            try:
                # Open YouTube
                adb.run_adb(serial, "shell", "monkey", "-p", self.youtube_pkg, "-c", "android.intent.category.LAUNCHER", "1")
                time.sleep(3)
                
                # Tap notification bell
                adb.run_adb(serial, "shell", "input", "tap", "800", "120")
                time.sleep(2)
                
                # Scroll through notifications
                for _ in range(3):
                    adb.run_adb(serial, "shell", "input", "swipe", "540", "1500", "540", "500")
                    time.sleep(1)
                
                return "Notifications checked"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(check_on_device, serials)
    
    def get_video_stats(self, serials: List[str]):
        """Get video statistics (views, likes, etc.)"""
        def get_stats(serial):
            try:
                # Screenshot for OCR (simplified)
                adb.run_adb(serial, "shell", "screencap", "-p", "/sdcard/yt_stats.png")
                time.sleep(1)
                
                # Pull screenshot
                adb.run_adb(serial, "pull", "/sdcard/yt_stats.png", f"yt_stats_{serial}.png")
                
                return "Stats captured"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(get_stats, serials)
    
    def watch_url(self, serials: List[str], url: str):
        """Watch specific YouTube URL"""
        def watch_on_device(serial):
            try:
                # Open YouTube with URL
                adb.run_adb(serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url)
                time.sleep(5)
                
                # Watch for random duration
                watch_time = random.randint(30, 120)
                time.sleep(watch_time)
                
                return f"Watched URL for {watch_time}s"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(watch_on_device, serials)
    
    def warmup_channel(self, serials: List[str], keywords: List[str], warmup_type: str = "Keyword Search Warmup"):
        """Warmup channel with natural activity"""
        self.running = True
        
        def warmup_on_device(serial):
            try:
                for keyword in keywords[:5]:  # Use first 5 keywords
                    if not self.running:
                        break
                    
                    if "Search" in warmup_type:
                        # Search and watch
                        self.search_and_watch([serial], keyword)
                        time.sleep(random.randint(5, 15))
                    
                    if "Feed" in warmup_type or "Mixed" in warmup_type:
                        # Scroll through feed
                        self._scroll_feed(serial)
                        time.sleep(random.randint(5, 15))
                
                return "Warmup complete"
            except Exception as e:
                return f"Error: {str(e)}"
        
        with ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(warmup_on_device, serials)
        
        self.running = False
    
    def _scroll_feed(self, serial: str):
        """Scroll through YouTube feed naturally"""
        for _ in range(5):
            adb.run_adb(serial, "shell", "input", "swipe", "540", "1500", "540", "600")
            time.sleep(random.uniform(1.0, 3.0))
    
    def stop_warmup(self):
        """Stop warmup process"""
        self.running = False
