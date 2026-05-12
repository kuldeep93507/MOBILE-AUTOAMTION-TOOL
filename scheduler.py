"""
Task Scheduler - Automated task scheduling for YouTube and AdSense
"""

import time
import threading
from datetime import datetime, timedelta
from typing import Optional, Callable


class TaskScheduler:
    """Schedule automated tasks"""
    
    def __init__(self):
        self.yt_scheduler_thread: Optional[threading.Thread] = None
        self.adsense_scheduler_thread: Optional[threading.Thread] = None
        self.yt_running = False
        self.adsense_running = False
        self._yt_stop_event = threading.Event()
        self._adsense_stop_event = threading.Event()

    @staticmethod
    def _is_within_window(now: datetime, start: datetime, end: datetime) -> bool:
        """Support normal + cross-midnight windows."""
        now_t = now.time()
        start_t = start.time()
        end_t = end.time()
        if start_t <= end_t:
            return start_t <= now_t <= end_t
        return now_t >= start_t or now_t <= end_t

    @staticmethod
    def _safe_interval_seconds(interval_min: int) -> int:
        return max(1, int(interval_min)) * 60
    
    def start_youtube_schedule(self, start_time: str, end_time: str, interval_min: int, action: str):
        """Start YouTube scheduler"""
        self.yt_running = True
        self._yt_stop_event.clear()
        
        def schedule_loop():
            while self.yt_running:
                now = datetime.now()
                start = datetime.strptime(start_time, "%H:%M")
                end = datetime.strptime(end_time, "%H:%M")
                
                # Check if current time is within schedule window
                if self._is_within_window(now, start, end):
                    print(f"[YouTube Scheduler] Executing: {action}")
                    # Execute action (would call YouTube bot methods)
                    if self._yt_stop_event.wait(5):
                        break
                
                # Sleep until next interval
                if self._yt_stop_event.wait(self._safe_interval_seconds(interval_min)):
                    break
        
        self.yt_scheduler_thread = threading.Thread(target=schedule_loop, daemon=True)
        self.yt_scheduler_thread.start()
    
    def stop_youtube_schedule(self):
        """Stop YouTube scheduler"""
        self.yt_running = False
        self._yt_stop_event.set()
        if self.yt_scheduler_thread:
            self.yt_scheduler_thread.join(timeout=5)
    
    def start_adsense_schedule(self, start_time: str, end_time: str, interval_min: int, duration_min: int):
        """Start AdSense scheduler"""
        self.adsense_running = True
        self._adsense_stop_event.clear()
        
        def schedule_loop():
            while self.adsense_running:
                now = datetime.now()
                start = datetime.strptime(start_time, "%H:%M")
                end = datetime.strptime(end_time, "%H:%M")
                
                # Check if current time is within schedule window
                if self._is_within_window(now, start, end):
                    print(f"[AdSense Scheduler] Starting {duration_min}min session")
                    # Execute AdSense traffic (would call AdSense bot methods)
                    duration_s = max(1, int(duration_min)) * 60
                    if self._adsense_stop_event.wait(duration_s):
                        break
                
                # Sleep until next interval
                if self._adsense_stop_event.wait(self._safe_interval_seconds(interval_min)):
                    break
        
        self.adsense_scheduler_thread = threading.Thread(target=schedule_loop, daemon=True)
        self.adsense_scheduler_thread.start()
    
    def stop_adsense_schedule(self):
        """Stop AdSense scheduler"""
        self.adsense_running = False
        self._adsense_stop_event.set()
        if self.adsense_scheduler_thread:
            self.adsense_scheduler_thread.join(timeout=5)
    
    def schedule_task(self, func: Callable, run_at: datetime):
        """Schedule a single task at specific time"""
        
        def delayed_execution():
            delay = (run_at - datetime.now()).total_seconds()
            if delay > 0:
                time.sleep(delay)
                func()
        
        thread = threading.Thread(target=delayed_execution, daemon=True)
        thread.start()
        return thread
    
    def get_schedule_status(self) -> dict:
        """Get current scheduler status"""
        return {
            "youtube_running": self.yt_running,
            "adsense_running": self.adsense_running,
            "youtube_thread_alive": self.yt_scheduler_thread.is_alive() if self.yt_scheduler_thread else False,
            "adsense_thread_alive": self.adsense_scheduler_thread.is_alive() if self.adsense_scheduler_thread else False,
        }
