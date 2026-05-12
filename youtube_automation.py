"""
YouTube Automation Module - GOD MODE
Human-like YouTube automation with anti-detection

Features:
- Search & Play (human-like)
- Like/Dislike/Subscribe/Bell
- Comment posting
- 144p quality setting
- Ad detection & skip
- Progress monitoring

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import random
import time
from typing import Optional, Dict, List
from dataclasses import dataclass

# Import human behavior
from human_behavior import HumanActions, HumanConfig
from visual_validator import VisualValidator, VisualValidatorConfig


# ============================================================
# Configuration
# ============================================================

@dataclass
class YouTubeConfig:
    """YouTube automation configuration"""
    
    # App settings
    youtube_package: str = "com.google.android.youtube"
    
    # Search settings
    search_delay_min: float = 2.0
    search_delay_max: float = 5.0
    
    # Video interaction
    watch_time_min: float = 30.0   # Minimum watch time (seconds)
    watch_time_max: float = 120.0  # Maximum watch time
    like_probability: float = 0.7   # 70% chance to like
    subscribe_probability: float = 0.3  # 30% chance to subscribe
    
    # Quality settings
    preferred_quality: str = "144p"  # Data saving
    
    # Ad handling
    max_ad_wait: float = 10.0  # Maximum ad wait time
    auto_skip_ads: bool = True
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 3.0


# ============================================================
# YouTube Automation Engine
# ============================================================

class YouTubeAutomation:
    """
    Complete YouTube automation with human-like behavior
    """
    
    def __init__(self, device, config: YouTubeConfig = None):
        """
        Args:
            device: ADB device object (uiautomator2 or PPADB)
            config: YouTube configuration
        """
        self.device = device
        self.config = config or YouTubeConfig()
        
        # Initialize human behavior
        human_config = HumanConfig()
        self.human = HumanActions(device, human_config)
        
        # Initialize visual validator
        visual_config = VisualValidatorConfig()
        self.validator = VisualValidator(device, visual_config)
        
        # State tracking
        self.current_video_url: Optional[str] = None
        self.is_playing: bool = False
        self.watch_start_time: Optional[float] = None
    
    async def launch_youtube(self) -> bool:
        """
        Launch YouTube app
        
        Returns:
            True if successful
        """
        try:
            print("🚀 Launching YouTube...")
            
            # Launch app via ADB
            if hasattr(self.device, 'app_start'):
                # uiautomator2
                self.device.app_start(self.config.youtube_package)
            elif hasattr(self.device, 'shell'):
                # PPADB
                self.device.shell(
                    f'am start -n {self.config.youtube_package}/.HomeActivity'
                )
            
            # Wait for app to load
            await self.human.human_wait(3, 5, "YouTube loading")
            
            print("✅ YouTube launched")
            return True
            
        except Exception as e:
            print(f"❌ Failed to launch YouTube: {e}")
            return False
    
    async def search_video(self, keyword: str) -> bool:
        """
        Search for video by keyword (human-like)
        
        Args:
            keyword: Search keyword
            
        Returns:
            True if successful
        """
        try:
            print(f"🔍 Searching: '{keyword}'")
            
            # Click search icon (coordinates may vary)
            await self.human.human_click(900, 150, "Search icon")
            await self.human.human_wait(1, 2, "Search box loading")
            
            # Type keyword
            await self.human.human_type(keyword, comment="Search keyword")
            await self.human.human_wait(1, 3, "Typing complete")
            
            # Press enter
            if hasattr(self.device, 'press'):
                self.device.press('enter')
            elif hasattr(self.device, 'shell'):
                self.device.shell('input keyevent 66')  # KEYCODE_ENTER
            
            # Wait for results
            await self.human.human_wait(
                self.config.search_delay_min,
                self.config.search_delay_max,
                "Search results loading"
            )
            
            print("✅ Search completed")
            return True
            
        except Exception as e:
            print(f"❌ Search failed: {e}")
            return False
    
    async def play_video(self, video_index: int = 0) -> bool:
        """
        Play video from search results
        
        Args:
            video_index: Which video to play (0 = first)
            
        Returns:
            True if successful
        """
        try:
            print(f"▶️ Playing video #{video_index + 1}")
            
            # Scroll to video (if needed)
            if video_index > 0:
                for _ in range(video_index):
                    await self.human.human_scroll("up", comment="Scroll to video")
                    await self.human.human_wait(0.5, 1.5, "Scrolling")
            
            # Click on video thumbnail (center of screen)
            # In real implementation, use image recognition to find thumbnail
            await self.human.human_click(540, 600, "Video thumbnail")
            
            # Wait for video to load
            await self.human.human_wait(2, 4, "Video loading")
            
            # Track state
            self.is_playing = True
            self.watch_start_time = time.time()
            
            print("✅ Video playing")
            return True
            
        except Exception as e:
            print(f"❌ Play video failed: {e}")
            return False
    
    async def play_video_url(self, url: str) -> bool:
        """
        Play video by direct URL
        
        Args:
            url: YouTube video URL
            
        Returns:
            True if successful
        """
        try:
            print(f"▶️ Playing URL: {url}")
            
            # Extract video ID from URL
            # Format: https://www.youtube.com/watch?v=VIDEO_ID
            # or: https://youtu.be/VIDEO_ID
            video_id = url.split('v=')[-1] if 'v=' in url else url.split('/')[-1]
            
            # Open YouTube with video ID
            if hasattr(self.device, 'shell'):
                self.device.shell(
                    f'am start -a android.intent.action.VIEW '
                    f'-d "https://www.youtube.com/watch?v={video_id}" '
                    f'{self.config.youtube_package}'
                )
            
            # Wait for video to load
            await self.human.human_wait(3, 5, "Video loading")
            
            # Track state
            self.is_playing = True
            self.current_video_url = url
            self.watch_start_time = time.time()
            
            print("✅ Video playing from URL")
            return True
            
        except Exception as e:
            print(f"❌ Play URL failed: {e}")
            return False
    
    async def like_video(self) -> bool:
        """
        Like the current video (human-like)
        
        Returns:
            True if successful
        """
        try:
            # Random chance to like (human behavior)
            if random.random() > self.config.like_probability:
                print("🎲 Skipping like (random choice)")
                return True
            
            print("👍 Liking video...")
            
            # Human thinking time
            await self.human.human_wait(2, 6, "Reading video")
            
            # Click like button (coordinates approximate)
            await self.human.human_click(300, 1700, "Like button")
            
            # Wait for confirmation
            await self.human.human_wait(0.5, 1.5, "Like processing")
            
            print("✅ Video liked")
            return True
            
        except Exception as e:
            print(f"❌ Like failed: {e}")
            return False
    
    async def dislike_video(self) -> bool:
        """
        Dislike the current video
        
        Returns:
            True if successful
        """
        try:
            print("👎 Disliking video...")
            
            # Human delay
            await self.human.human_wait(1, 3, "Thinking")
            
            # Click dislike button
            await self.human.human_click(500, 1700, "Dislike button")
            
            await self.human.human_wait(0.5, 1.0, "Dislike processing")
            
            print("✅ Video disliked")
            return True
            
        except Exception as e:
            print(f"❌ Dislike failed: {e}")
            return False
    
    async def subscribe_channel(self) -> bool:
        """
        Subscribe to channel (human-like)
        
        Returns:
            True if successful
        """
        try:
            # Random chance to subscribe
            if random.random() > self.config.subscribe_probability:
                print("🎲 Skipping subscribe (random choice)")
                return True
            
            print("🔔 Subscribing to channel...")
            
            # Human thinking time
            await self.human.human_wait(3, 8, "Considering subscription")
            
            # Click subscribe button
            await self.human.human_click(700, 300, "Subscribe button")
            
            # Wait for confirmation
            await self.human.human_wait(1, 2, "Subscription processing")
            
            print("✅ Channel subscribed")
            return True
            
        except Exception as e:
            print(f"❌ Subscribe failed: {e}")
            return False
    
    async def enable_notifications(self) -> bool:
        """
        Enable bell notifications (human-like)
        
        Returns:
            True if successful
        """
        try:
            print("🔔 Enabling notifications...")
            
            # Click bell icon
            await self.human.human_click(850, 300, "Bell icon")
            
            # Wait for menu
            await self.human.human_wait(0.5, 1.5, "Menu loading")
            
            # Select "All" notifications
            await self.human.human_click(540, 1200, "All notifications")
            
            await self.human.human_wait(0.5, 1.0, "Notification setting")
            
            print("✅ Notifications enabled")
            return True
            
        except Exception as e:
            print(f"❌ Enable notifications failed: {e}")
            return False
    
    async def comment_on_video(self, comment_text: str) -> bool:
        """
        Post comment on video (human-like typing)
        
        Args:
            comment_text: Comment to post
            
        Returns:
            True if successful
        """
        try:
            print(f"💬 Commenting: '{comment_text[:30]}...'")
            
            # Scroll down to comment section
            await self.human.human_scroll("up", distance=800, comment="Scroll to comments")
            await self.human.human_wait(1, 3, "Scrolling")
            
            # Click comment box
            await self.human.human_click(540, 1500, "Comment box")
            await self.human.human_wait(1, 2, "Comment box loading")
            
            # Type comment (character by character - very human!)
            await self.human.human_type(comment_text, comment="Comment text")
            await self.human.human_wait(0.5, 1.5, "Typing complete")
            
            # Click post button
            await self.human.human_click(950, 200, "Post button")
            await self.human.human_wait(1, 3, "Comment posting")
            
            print("✅ Comment posted")
            return True
            
        except Exception as e:
            print(f"❌ Comment failed: {e}")
            return False
    
    async def set_quality_144p(self) -> bool:
        """
        Set video quality to 144p (data saving)
        
        Returns:
            True if successful
        """
        try:
            print("⚙️ Setting quality to 144p...")
            
            # Click three dots menu
            await self.human.human_click(950, 150, "Menu button")
            await self.human.human_wait(0.5, 1.5, "Menu loading")
            
            # Click "Quality" option
            await self.human.human_click(540, 1200, "Quality option")
            await self.human.human_wait(0.5, 1.0, "Quality menu loading")
            
            # Click "Advanced"
            await self.human.human_click(540, 1500, "Advanced settings")
            await self.human.human_wait(0.5, 1.5, "Advanced menu loading")
            
            # Click 144p
            await self.human.human_click(540, 1600, "144p option")
            await self.human.human_wait(0.5, 1.0, "Quality changing")
            
            print("✅ Quality set to 144p")
            return True
            
        except Exception as e:
            print(f"❌ Set quality failed: {e}")
            return False
    
    async def handle_ads(self) -> bool:
        """
        Detect and handle ads
        
        Returns:
            True if ad handled or no ad
        """
        try:
            # Wait for ad detection
            result = await self.validator.wait_for_element(
                "ad",
                timeout=self.config.max_ad_wait,
                check_interval=1.0
            )
            
            if result["status"] == "ad":
                print("📺 Ad detected!")
                
                if self.config.auto_skip_ads:
                    # Wait for skip button to appear
                    await self.human.human_wait(3, 5, "Waiting for skip button")
                    
                    # Click skip button
                    await self.human.human_click(850, 1700, "Skip ad button")
                    await self.human.human_wait(0.5, 1.5, "Ad skipped")
                    
                    print("✅ Ad skipped")
                    return True
            
            return True  # No ad or ad handled
            
        except Exception as e:
            print(f"❌ Ad handling failed: {e}")
            return False
    
    async def watch_video(self, duration: float = None) -> bool:
        """
        Watch video for random duration (human-like)
        
        Args:
            duration: Specific duration (optional, random if None)
            
        Returns:
            True if successful
        """
        try:
            # Determine watch time
            if duration is None:
                watch_time = random.uniform(
                    self.config.watch_time_min,
                    self.config.watch_time_max
                )
            else:
                watch_time = duration
            
            print(f"👀 Watching video for {watch_time:.1f}s...")
            
            # Random scrolling during watch
            scroll_times = random.randint(1, 3)
            for _ in range(scroll_times):
                await self.human.human_scroll("up", distance=200, comment="Casual scroll")
                await self.human.human_wait(5, 15, "Watching")
            
            # Wait remaining time
            remaining = watch_time - (scroll_times * 10)
            if remaining > 0:
                await self.human.human_wait(remaining, remaining + 5, "Watching video")
            
            print("✅ Video watch complete")
            return True
            
        except Exception as e:
            print(f"❌ Watch video failed: {e}")
            return False
    
    async def full_automation(self, 
                             keyword: str = None,
                             video_url: str = None,
                             actions: List[str] = None) -> Dict:
        """
        Complete YouTube automation workflow
        
        Args:
            keyword: Search keyword (optional)
            video_url: Direct video URL (optional)
            actions: List of actions to perform
                    ["like", "subscribe", "comment", "144p", "bell"]
            
        Returns:
            Result dictionary
        """
        result = {
            "success": False,
            "actions_completed": [],
            "errors": []
        }
        
        try:
            print("\n" + "="*50)
            print("🎬 YOUTUBE AUTOMATION - GOD MODE")
            print("="*50)
            
            # Step 1: Launch YouTube
            if not await self.launch_youtube():
                result["errors"].append("Failed to launch YouTube")
                return result
            
            # Step 2: Open video
            if video_url:
                if not await self.play_video_url(video_url):
                    result["errors"].append("Failed to play video URL")
                    return result
            elif keyword:
                if not await self.search_video(keyword):
                    result["errors"].append("Failed to search")
                    return result
                if not await self.play_video():
                    result["errors"].append("Failed to play video")
                    return result
            
            result["actions_completed"].append("video_played")
            
            # Step 3: Handle ads
            await self.handle_ads()
            
            # Step 4: Set quality
            if not actions or "144p" in actions:
                if await self.set_quality_144p():
                    result["actions_completed"].append("quality_144p")
            
            # Step 5: Watch video
            if await self.watch_video():
                result["actions_completed"].append("video_watched")
            
            # Step 6: Perform actions
            if actions is None:
                actions = ["like", "subscribe", "bell", "comment"]
            
            for action in actions:
                if action == "like":
                    if await self.like_video():
                        result["actions_completed"].append("liked")
                elif action == "dislike":
                    if await self.dislike_video():
                        result["actions_completed"].append("disliked")
                elif action == "subscribe":
                    if await self.subscribe_channel():
                        result["actions_completed"].append("subscribed")
                elif action == "bell":
                    if await self.enable_notifications():
                        result["actions_completed"].append("notifications_enabled")
                elif action == "comment":
                    comment = "Great video! Thanks for sharing 👍"
                    if await self.comment_on_video(comment):
                        result["actions_completed"].append("commented")
            
            result["success"] = True
            print("\n✅ YouTube automation completed!")
            
        except Exception as e:
            print(f"\n❌ YouTube automation failed: {e}")
            result["errors"].append(str(e))
        
        finally:
            return result


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of YouTube automation"""
    
    print("🎯 YouTube Automation Module - Example")
    print("="*50)
    
    print("\n✅ YouTube Automation Ready!")
    print("\nTo use with real device:")
    print("  1. Connect device via ADB")
    print("  2. Pass device object to YouTubeAutomation")
    print("  3. Call automation.full_automation(keyword='python tutorial')")


if __name__ == "__main__":
    asyncio.run(example_usage())
