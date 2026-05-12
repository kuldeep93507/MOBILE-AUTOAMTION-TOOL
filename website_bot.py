"""
Website Bot Module - GOD MODE
Human-like website automation for AdSense

Features:
- Single URL visit
- Google search + visit
- Bulk website automation
- Human-like scrolling
- Dwell time randomization
- Cache clearing

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import random
from typing import List, Optional, Dict
from dataclasses import dataclass

# Import human behavior
from human_behavior import HumanActions, HumanConfig
from visual_validator import VisualValidator, VisualValidatorConfig


# ============================================================
# Configuration
# ============================================================

@dataclass
class WebsiteBotConfig:
    """Website bot configuration"""
    
    # Browser settings
    browser_package: str = "com.android.chrome"  # Chrome
    
    # Visit settings
    min_dwell_time: float = 15.0   # Minimum time on page
    max_dwell_time: float = 60.0   # Maximum time on page
    scroll_count_min: int = 2
    scroll_count_max: int = 5
    
    # Search settings
    search_delay_min: float = 2.0
    search_delay_max: float = 5.0
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 3.0


# ============================================================
# Website Bot
# ============================================================

class WebsiteBot:
    """
    Human-like website automation
    """
    
    def __init__(self, device, config: WebsiteBotConfig = None):
        """
        Args:
            device: ADB device object
            config: Bot configuration
        """
        self.device = device
        self.config = config or WebsiteBotConfig()
        
        # Initialize human behavior
        human_config = HumanConfig()
        self.human = HumanActions(device, human_config)
        
        # Initialize visual validator
        visual_config = VisualValidatorConfig()
        self.validator = VisualValidator(device, visual_config)
    
    async def launch_browser(self) -> bool:
        """
        Launch Chrome browser
        
        Returns:
            True if successful
        """
        try:
            print("🌐 Launching browser...")
            
            # Launch Chrome
            if hasattr(self.device, 'app_start'):
                self.device.app_start(self.config.browser_package)
            elif hasattr(self.device, 'shell'):
                self.device.shell(
                    f'am start -n {self.config.browser_package}/.Main'
                )
            
            # Wait for browser to load
            await self.human.human_wait(3, 5, "Browser loading")
            
            print("✅ Browser launched")
            return True
            
        except Exception as e:
            print(f"❌ Browser launch failed: {e}")
            return False
    
    async def visit_url(self, url: str) -> bool:
        """
        Visit a specific URL (human-like)
        
        Args:
            url: Website URL
            
        Returns:
            True if successful
        """
        try:
            print(f"🔗 Visiting: {url}")
            
            # Click address bar
            await self.human.human_click(540, 150, "Address bar")
            await self.human.human_wait(0.5, 1.5, "Address bar focused")
            
            # Type URL
            await self.human.human_type(url, comment="URL")
            await self.human.human_wait(0.5, 1.0, "URL typed")
            
            # Press enter
            if hasattr(self.device, 'press'):
                self.device.press('enter')
            elif hasattr(self.device, 'shell'):
                self.device.shell('input keyevent 66')
            
            # Wait for page load
            await self.human.human_wait(3, 6, "Page loading")
            
            print("✅ URL visited")
            return True
            
        except Exception as e:
            print(f"❌ Visit URL failed: {e}")
            return False
    
    async def google_search(self, keyword: str) -> bool:
        """
        Search on Google (human-like)
        
        Args:
            keyword: Search keyword
            
        Returns:
            True if successful
        """
        try:
            print(f"🔍 Google searching: '{keyword}'")
            
            # Go to google.com
            await self.visit_url("https://www.google.com")
            await self.human.human_wait(2, 4, "Google loaded")
            
            # Click search box
            await self.human.human_click(540, 400, "Search box")
            await self.human.human_wait(0.5, 1.5, "Search box focused")
            
            # Type keyword
            await self.human.human_type(keyword, comment="Search keyword")
            await self.human.human_wait(1, 3, "Typing complete")
            
            # Press search
            await self.human.human_click(900, 400, "Search button")
            await self.human.human_wait(3, 6, "Search results loading")
            
            print("✅ Google search completed")
            return True
            
        except Exception as e:
            print(f"❌ Google search failed: {e}")
            return False
    
    async def click_search_result(self, result_index: int = 0) -> bool:
        """
        Click on search result
        
        Args:
            result_index: Which result to click (0 = first)
            
        Returns:
            True if successful
        """
        try:
            print(f"👆 Clicking search result #{result_index + 1}")
            
            # Scroll to result if needed
            if result_index > 0:
                for _ in range(result_index):
                    await self.human.human_scroll("up", comment="Scroll to result")
                    await self.human.human_wait(0.5, 1.5, "Scrolling")
            
            # Click result (approximate coordinates)
            await self.human.human_click(540, 600, "Search result")
            await self.human.human_wait(3, 6, "Page loading")
            
            print("✅ Search result clicked")
            return True
            
        except Exception as e:
            print(f"❌ Click result failed: {e}")
            return False
    
    async def human_browse(self, dwell_time: float = None) -> bool:
        """
        Human-like browsing behavior
        
        Args:
            dwell_time: Time to spend on page (random if None)
            
        Returns:
            True if successful
        """
        try:
            # Determine dwell time
            if dwell_time is None:
                dwell_time = random.uniform(
                    self.config.min_dwell_time,
                    self.config.max_dwell_time
                )
            
            print(f"👀 Browsing for {dwell_time:.1f}s...")
            
            # Scroll down
            scroll_count = random.randint(
                self.config.scroll_count_min,
                self.config.scroll_count_max
            )
            
            for i in range(scroll_count):
                await self.human.human_scroll("up", comment=f"Scroll {i+1}")
                await self.human.human_wait(3, 8, "Reading content")
            
            # Maybe scroll up a bit
            if random.random() > 0.5:
                await self.human.human_scroll("down", distance=200, comment="Scroll back up")
                await self.human.human_wait(2, 5, "Re-reading")
            
            # Random pause (human thinking)
            await self.human.human_wait(2, 6, "Thinking")
            
            print("✅ Browse complete")
            return True
            
        except Exception as e:
            print(f"❌ Browse failed: {e}")
            return False
    
    async def clear_cache(self) -> bool:
        """
        Clear browser cache and cookies
        
        Returns:
            True if successful
        """
        try:
            print("🗑️ Clearing browser cache...")
            
            # Go to Chrome settings
            await self.human.human_click(950, 150, "Menu button")
            await self.human.human_wait(0.5, 1.5, "Menu loading")
            
            # Click "History"
            await self.human.human_click(540, 800, "History")
            await self.human.human_wait(1, 2, "History loading")
            
            # Click "Clear browsing data"
            await self.human.human_click(540, 200, "Clear browsing data")
            await self.human.human_wait(1, 2, "Dialog loading")
            
            # Select time range "All time"
            await self.human.human_click(540, 600, "Time range")
            await self.human.human_wait(0.5, 1.0, "Menu loading")
            
            # Select "All time"
            await self.human.human_click(540, 1400, "All time")
            await self.human.human_wait(0.5, 1.0, "Selection complete")
            
            # Click "Clear data"
            await self.human.human_click(700, 1800, "Clear data button")
            await self.human.human_wait(2, 4, "Cache clearing")
            
            print("✅ Cache cleared")
            return True
            
        except Exception as e:
            print(f"❌ Clear cache failed: {e}")
            return False
    
    async def full_visit_workflow(self, url: str) -> Dict:
        """
        Complete website visit workflow
        
        Args:
            url: Website URL
            
        Returns:
            Result dictionary
        """
        result = {
            "success": False,
            "url": url,
            "actions_completed": [],
            "errors": []
        }
        
        try:
            print("\n" + "="*50)
            print("🌐 WEBSITE BOT - GOD MODE")
            print("="*50)
            
            # Step 1: Launch browser
            if not await self.launch_browser():
                result["errors"].append("Failed to launch browser")
                return result
            
            # Step 2: Visit URL
            if not await self.visit_url(url):
                result["errors"].append("Failed to visit URL")
                return result
            
            result["actions_completed"].append("url_visited")
            
            # Step 3: Human browse
            if await self.human_browse():
                result["actions_completed"].append("browsed")
            
            result["success"] = True
            print("\n✅ Website visit completed!")
            
        except Exception as e:
            print(f"\n❌ Website visit failed: {e}")
            result["errors"].append(str(e))
        
        finally:
            return result
    
    async def full_search_workflow(self, keyword: str, 
                                  click_result: bool = True,
                                  result_index: int = 0) -> Dict:
        """
        Complete Google search + visit workflow
        
        Args:
            keyword: Search keyword
            click_result: Whether to click a result
            result_index: Which result to click
            
        Returns:
            Result dictionary
        """
        result = {
            "success": False,
            "keyword": keyword,
            "actions_completed": [],
            "errors": []
        }
        
        try:
            print("\n" + "="*50)
            print("🔍 GOOGLE SEARCH BOT - GOD MODE")
            print("="*50)
            
            # Step 1: Launch browser
            if not await self.launch_browser():
                result["errors"].append("Failed to launch browser")
                return result
            
            # Step 2: Google search
            if not await self.google_search(keyword):
                result["errors"].append("Failed to search")
                return result
            
            result["actions_completed"].append("searched")
            
            # Step 3: Click result
            if click_result:
                if await self.click_search_result(result_index):
                    result["actions_completed"].append("result_clicked")
                    
                    # Step 4: Browse
                    if await self.human_browse():
                        result["actions_completed"].append("browsed")
            
            result["success"] = True
            print("\n✅ Search workflow completed!")
            
        except Exception as e:
            print(f"\n❌ Search workflow failed: {e}")
            result["errors"].append(str(e))
        
        finally:
            return result
    
    async def bulk_visit(self, urls: List[str]) -> Dict:
        """
        Visit multiple websites
        
        Args:
            urls: List of URLs
            
        Returns:
            Result dictionary
        """
        results = {
            "total": len(urls),
            "successful": 0,
            "failed": 0,
            "details": []
        }
        
        for i, url in enumerate(urls):
            print(f"\n{'='*50}")
            print(f"📊 Website {i+1}/{len(urls)}")
            print(f"{'='*50}")
            
            result = await self.full_visit_workflow(url)
            results["details"].append(result)
            
            if result["success"]:
                results["successful"] += 1
            else:
                results["failed"] += 1
            
            # Clear cache between visits
            if i < len(urls) - 1:
                await self.clear_cache()
                await self.human.human_wait(2, 4, "Cache cleared, waiting")
        
        print(f"\n✅ Bulk visit complete: {results['successful']}/{results['total']} successful")
        return results


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of website bot"""
    
    print("🎯 Website Bot Module - Example")
    print("="*50)
    
    print("\n✅ Website Bot Ready!")
    print("\nTo use with real device:")
    print("  1. Connect device via ADB")
    print("  2. Pass device object to WebsiteBot")
    print("  3. Call bot.full_visit_workflow('https://example.com')")


if __name__ == "__main__":
    asyncio.run(example_usage())
