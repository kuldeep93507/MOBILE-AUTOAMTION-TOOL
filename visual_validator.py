"""
Visual Validator Module - GOD MODE
Uses OpenCV to validate screen states and detect issues

Features:
- Ad detection
- CAPTCHA detection
- Error popup detection
- Success confirmation
- Screenshot analysis

Author: MMB Jarvis Team
Version: 4.0
"""

import cv2
import numpy as np
import asyncio
from typing import Tuple, List, Optional, Dict
from dataclasses import dataclass
from pathlib import Path


# ============================================================
# Configuration
# ============================================================

@dataclass
class VisualValidatorConfig:
    """Visual validation configuration"""
    
    # Screenshot settings
    screenshot_dir: str = "screenshots"
    template_dir: str = "templates"
    
    # Detection thresholds
    ad_match_threshold: float = 0.75
    captcha_match_threshold: float = 0.70
    error_match_threshold: float = 0.80
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 2.0


# ============================================================
# Screen Analyzer
# ============================================================

class ScreenAnalyzer:
    """
    Analyzes screenshots for various conditions
    """
    
    def __init__(self, config: VisualValidatorConfig = None):
        self.config = config or VisualValidatorConfig()
        self.ensure_dirs()
    
    def ensure_dirs(self):
        """Create necessary directories"""
        Path(self.config.screenshot_dir).mkdir(parents=True, exist_ok=True)
        Path(self.config.template_dir).mkdir(parents=True, exist_ok=True)
    
    def load_screenshot(self, screenshot_path: str) -> np.ndarray:
        """
        Load screenshot from file
        
        Args:
            screenshot_path: Path to screenshot
            
        Returns:
            numpy array (image)
        """
        try:
            image = cv2.imread(screenshot_path)
            if image is None:
                raise ValueError(f"Could not load image: {screenshot_path}")
            return image
        except Exception as e:
            print(f"❌ Failed to load screenshot: {e}")
            return None
    
    def template_match(self, image: np.ndarray, 
                      template_path: str,
                      threshold: float = 0.75) -> Tuple[bool, float, Tuple[int, int]]:
        """
        Template matching to find pattern in image
        
        Args:
            image: Screenshot image
            template_path: Path to template image
            threshold: Match threshold (0.0 to 1.0)
            
        Returns:
            (found, confidence, location)
        """
        try:
            # Load template
            template = cv2.imread(template_path)
            if template is None:
                return False, 0.0, (0, 0)
            
            # Perform template matching
            result = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
            
            # Check threshold
            found = max_val >= threshold
            location = max_loc
            
            return found, max_val, location
            
        except Exception as e:
            print(f"❌ Template match failed: {e}")
            return False, 0.0, (0, 0)
    
    def detect_ads(self, screenshot: np.ndarray) -> List[Dict]:
        """
        Detect ads in screenshot
        
        Args:
            screenshot: Screenshot image
            
        Returns:
            List of detected ads with location and confidence
        """
        detected_ads = []
        
        # Template paths for common ad elements
        ad_templates = [
            "templates/ad_skip.png",
            "templates/ad_close.png",
            "templates/ad_banner.png"
        ]
        
        for template_path in ad_templates:
            if not Path(template_path).exists():
                continue
            
            found, confidence, location = self.template_match(
                screenshot, template_path, self.config.ad_match_threshold
            )
            
            if found:
                detected_ads.append({
                    "type": "ad",
                    "confidence": confidence,
                    "location": location,
                    "template": template_path
                })
        
        return detected_ads
    
    def detect_captcha(self, screenshot: np.ndarray) -> List[Dict]:
        """
        Detect CAPTCHA in screenshot
        
        Args:
            screenshot: Screenshot image
            
        Returns:
            List of detected CAPTCHAs
        """
        detected_captchas = []
        
        # Common CAPTCHA patterns
        captcha_templates = [
            "templates/captcha_geetest.png",
            "templates/captcha_recaptcha.png",
            "templates/captcha_hcaptcha.png"
        ]
        
        for template_path in captcha_templates:
            if not Path(template_path).exists():
                continue
            
            found, confidence, location = self.template_match(
                screenshot, template_path, self.config.captcha_match_threshold
            )
            
            if found:
                detected_captchas.append({
                    "type": "captcha",
                    "confidence": confidence,
                    "location": location,
                    "template": template_path
                })
        
        return detected_captchas
    
    def detect_errors(self, screenshot: np.ndarray) -> List[Dict]:
        """
        Detect error popups in screenshot
        
        Args:
            screenshot: Screenshot image
            
        Returns:
            List of detected errors
        """
        detected_errors = []
        
        # Error patterns
        error_templates = [
            "templates/error_popup.png",
            "templates/error_network.png",
            "templates/error_crash.png"
        ]
        
        for template_path in error_templates:
            if not Path(template_path).exists():
                continue
            
            found, confidence, location = self.template_match(
                screenshot, template_path, self.config.error_match_threshold
            )
            
            if found:
                detected_errors.append({
                    "type": "error",
                    "confidence": confidence,
                    "location": location,
                    "template": template_path
                })
        
        return detected_errors
    
    def detect_success(self, screenshot: np.ndarray) -> bool:
        """
        Detect success indicators (checkmarks, completion messages)
        
        Args:
            screenshot: Screenshot image
            
        Returns:
            True if success detected
        """
        success_templates = [
            "templates/success_checkmark.png",
            "templates/success_message.png",
            "templates/subscribed.png",
            "templates/liked.png"
        ]
        
        for template_path in success_templates:
            if not Path(template_path).exists():
                continue
            
            found, confidence, location = self.template_match(
                screenshot, template_path, 0.75
            )
            
            if found:
                return True
        
        return False
    
    def analyze_screen(self, screenshot: np.ndarray) -> Dict:
        """
        Complete screen analysis
        
        Args:
            screenshot: Screenshot image
            
        Returns:
            Complete analysis result
        """
        result = {
            "ads": self.detect_ads(screenshot),
            "captchas": self.detect_captcha(screenshot),
            "errors": self.detect_errors(screenshot),
            "success": self.detect_success(screenshot),
            "timestamp": asyncio.get_event_loop().time()
        }
        
        # Determine overall status
        if result["errors"]:
            result["status"] = "error"
        elif result["captchas"]:
            result["status"] = "captcha"
        elif result["ads"]:
            result["status"] = "ad"
        elif result["success"]:
            result["status"] = "success"
        else:
            result["status"] = "normal"
        
        return result


# ============================================================
# Visual Validator
# ============================================================

class VisualValidator:
    """
    Main visual validator class
    Handles screenshot capture and validation
    """
    
    def __init__(self, device, config: VisualValidatorConfig = None):
        """
        Args:
            device: ADB device object
            config: Validator configuration
        """
        self.device = device
        self.config = config or VisualValidatorConfig()
        self.analyzer = ScreenAnalyzer(self.config)
        self.screenshot_count = 0
    
    async def take_screenshot(self, save_path: str = None) -> Optional[str]:
        """
        Take screenshot from device
        
        Args:
            save_path: Path to save screenshot (optional)
            
        Returns:
            Path to screenshot file
        """
        try:
            # Generate filename
            if save_path is None:
                self.screenshot_count += 1
                save_path = f"{self.config.screenshot_dir}/screenshot_{self.screenshot_count}.png"
            
            # Take screenshot via ADB
            if hasattr(self.device, 'shell'):
                # PPADB
                self.device.shell(f'screencap -p /sdcard/screenshot.png')
                self.device.shell(f'pull /sdcard/screenshot.png {save_path}')
            elif hasattr(self.device, 'screenshot'):
                # uiautomator2
                screenshot = self.device.screenshot()
                screenshot.save(save_path)
            
            return save_path
            
        except Exception as e:
            print(f"❌ Screenshot failed: {e}")
            return None
    
    async def validate_screen(self, 
                            expected_state: str = "normal",
                            max_retries: int = None) -> Dict:
        """
        Validate screen state with retries
        
        Args:
            expected_state: Expected state ("normal", "success", etc.)
            max_retries: Maximum retry attempts
            
        Returns:
            Validation result
        """
        max_retries = max_retries or self.config.max_retries
        
        for attempt in range(max_retries):
            try:
                # Take screenshot
                screenshot_path = await self.take_screenshot()
                if not screenshot_path:
                    continue
                
                # Load screenshot
                screenshot = self.analyzer.load_screenshot(screenshot_path)
                if screenshot is None:
                    continue
                
                # Analyze screen
                result = self.analyzer.analyze_screen(screenshot)
                
                # Check if result matches expectation
                if result["status"] == expected_state or result["success"]:
                    print(f"✅ Screen validation passed (attempt {attempt+1})")
                    return result
                
                # Wait before retry
                if attempt < max_retries - 1:
                    print(f"⏳ Screen validation failed, retrying... ({attempt+1}/{max_retries})")
                    await asyncio.sleep(self.config.retry_delay)
                
            except Exception as e:
                print(f"❌ Validation error (attempt {attempt+1}): {e}")
                await asyncio.sleep(self.config.retry_delay)
        
        print(f"❌ Screen validation failed after {max_retries} attempts")
        return {"status": "failed", "error": "Max retries exceeded"}
    
    async def wait_for_element(self, 
                              element_type: str,
                              timeout: float = 30.0,
                              check_interval: float = 1.0) -> Dict:
        """
        Wait for specific element to appear on screen
        
        Args:
            element_type: Type of element ("ad", "captcha", "success", "error")
            timeout: Maximum wait time in seconds
            check_interval: Check interval in seconds
            
        Returns:
            Element detection result
        """
        start_time = asyncio.get_event_loop().time()
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            try:
                # Take screenshot
                screenshot_path = await self.take_screenshot()
                if not screenshot_path:
                    await asyncio.sleep(check_interval)
                    continue
                
                # Load and analyze
                screenshot = self.analyzer.load_screenshot(screenshot_path)
                if screenshot is None:
                    await asyncio.sleep(check_interval)
                    continue
                
                result = self.analyzer.analyze_screen(screenshot)
                
                # Check if element detected
                if element_type == "ad" and result["ads"]:
                    print(f"✅ Ad detected!")
                    return result
                elif element_type == "captcha" and result["captchas"]:
                    print(f"✅ CAPTCHA detected!")
                    return result
                elif element_type == "success" and result["success"]:
                    print(f"✅ Success detected!")
                    return result
                elif element_type == "error" and result["errors"]:
                    print(f"✅ Error detected!")
                    return result
                
                # Wait before next check
                await asyncio.sleep(check_interval)
                
            except Exception as e:
                print(f"❌ Wait for element error: {e}")
                await asyncio.sleep(check_interval)
        
        print(f"❌ Element '{element_type}' not found within {timeout}s")
        return {"status": "timeout", "element": element_type}


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of visual validation"""
    
    print("🎯 Visual Validator Module - Example")
    print("="*50)
    
    # Create config
    config = VisualValidatorConfig()
    
    # Create validator (without device for demo)
    validator = VisualValidator(device=None, config=config)
    
    print("\n✅ Visual Validator Ready!")
    print("\nTo use with real device:")
    print("  1. Connect device via ADB")
    print("  2. Pass device object to VisualValidator")
    print("  3. Call validator.validate_screen()")


if __name__ == "__main__":
    asyncio.run(example_usage())
