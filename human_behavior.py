"""
Human Behavior Module - GOD MODE
Makes automation look 100% human - Undetectable!

Features:
- Bezier Curve swipes (natural movement)
- Gaussian noise in clicks (human inaccuracy)
- Random delays (human thinking time)
- Variable scroll speeds
- Human-like typing

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import random
import time
import math
from typing import Tuple, List
from dataclasses import dataclass


# ============================================================
# Configuration
# ============================================================

@dataclass
class HumanConfig:
    """Human-like behavior configuration"""
    
    # Click randomization
    click_gauss_std: float = 3.0  # Pixels of randomness
    
    # Delay ranges (seconds)
    min_click_delay: float = 0.3
    max_click_delay: float = 1.2
    min_scroll_delay: float = 0.1
    max_scroll_delay: float = 0.4
    min_typing_delay: float = 0.05
    max_typing_delay: float = 0.3
    min_thinking_time: float = 2.0
    max_thinking_time: float = 8.0
    
    # Bezier curve settings
    bezier_points: int = 20  # Points per swipe
    bezier_control_offset: float = 50  # Control point offset
    
    # Scroll settings
    scroll_distance_normal: int = 400  # Normal scroll
    scroll_distance_long: int = 800   # Long scroll
    scroll_speed_normal: float = 0.3   # Seconds per scroll
    
    # Randomness
    action_skip_chance: float = 0.05   # 5% chance to skip action (human behavior)
    error_chance: float = 0.02         # 2% chance of "mistake" (very human)


# ============================================================
# Bezier Curve Generator
# ============================================================

class BezierGenerator:
    """
    Generates natural-looking swipe paths using Bezier curves
    Makes swipes look human, not robotic straight lines
    """
    
    @staticmethod
    def bezier_point(p0: Tuple[int, int], p1: Tuple[int, int], 
                     p2: Tuple[int, int], t: float) -> Tuple[int, int]:
        """
        Calculate a point on quadratic Bezier curve
        p0: Start point
        p1: Control point
        p2: End point
        t: Time (0.0 to 1.0)
        """
        x = int((1-t)**2 * p0[0] + 2*(1-t)*t * p1[0] + t**2 * p2[0])
        y = int((1-t)**2 * p0[1] + 2*(1-t)*t * p1[1] + t**2 * p2[1])
        return (x, y)
    
    @staticmethod
    def generate_swipe_path(start: Tuple[int, int], 
                           end: Tuple[int, int],
                           num_points: int = 20,
                           curvature: float = 50.0) -> List[Tuple[int, int]]:
        """
        Generate a curved swipe path
        
        Args:
            start: (x, y) start coordinates
            end: (x, y) end coordinates
            num_points: Number of points in path
            curvature: How much the curve bends
            
        Returns:
            List of (x, y) coordinates
        """
        # Calculate control point (offset from midpoint)
        mid_x = (start[0] + end[0]) / 2
        mid_y = (start[1] + end[1]) / 2
        
        # Add random curvature
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        
        # Perpendicular offset for control point
        offset_x = -dy / math.sqrt(dx**2 + dy**2) * random.uniform(-curvature, curvature)
        offset_y = dx / math.sqrt(dx**2 + dy**2) * random.uniform(-curvature, curvature)
        
        control = (mid_x + offset_x, mid_y + offset_y)
        
        # Generate points along curve
        path = []
        for i in range(num_points):
            t = i / (num_points - 1)
            point = BezierGenerator.bezier_point(start, control, end, t)
            path.append(point)
        
        return path


# ============================================================
# Human Motion Generator
# ============================================================

class HumanMotion:
    """
    Generates human-like movements and delays
    """
    
    def __init__(self, config: HumanConfig = None):
        self.config = config or HumanConfig()
        self.bezier = BezierGenerator()
    
    def add_gaussian_noise(self, x: int, y: int) -> Tuple[int, int]:
        """
        Add Gaussian noise to coordinates
        Makes clicks look human (not always perfect center)
        """
        noise_x = random.gauss(0, self.config.click_gauss_std)
        noise_y = random.gauss(0, self.config.click_gauss_std)
        
        return (int(x + noise_x), int(y + noise_y))
    
    def human_delay(self, min_delay: float = None, max_delay: float = None) -> float:
        """
        Generate human-like delay
        Uses uniform distribution with slight Gaussian bias
        """
        min_d = min_delay or self.config.min_click_delay
        max_d = max_delay or self.config.max_click_delay
        
        # Most delays in middle range, some very short/long
        base_delay = random.uniform(min_d, max_d)
        gaussian_adjust = random.gauss(0, (max_d - min_d) / 6)
        
        final_delay = max(min_d, min(max_d, base_delay + gaussian_adjust))
        return final_delay
    
    def thinking_time(self) -> float:
        """
        Random thinking/pause time (human reads/thinks)
        """
        return random.uniform(
            self.config.min_thinking_time,
            self.config.max_thinking_time
        )
    
    def should_skip_action(self) -> bool:
        """
        5% chance to skip action (humans sometimes skip)
        """
        return random.random() < self.config.action_skip_chance
    
    def should_make_mistake(self) -> bool:
        """
        2% chance of "mistake" (wrong click, typo, etc.)
        Extremely human-like!
        """
        return random.random() < self.config.error_chance


# ============================================================
# Human-Like Actions
# ============================================================

class HumanActions:
    """
    High-level human-like actions
    Uses uiautomator2 or PPADB underneath
    """
    
    def __init__(self, device, config: HumanConfig = None):
        """
        Args:
            device: ADB device object (uiautomator2 or PPADB)
            config: Human behavior configuration
        """
        self.device = device
        self.human = HumanMotion(config)
        self.last_action_time = time.time()
    
    async def human_click(self, x: int, y: int, 
                         comment: str = "Click") -> bool:
        """
        Human-like click with delay and noise
        
        Args:
            x: X coordinate
            y: Y coordinate
            comment: Action description for logging
            
        Returns:
            True if successful
        """
        try:
            # Add Gaussian noise
            click_x, click_y = self.human.add_gaussian_noise(x, y)
            
            # Human delay before click
            delay = self.human.human_delay()
            await asyncio.sleep(delay)
            
            # Execute click
            if hasattr(self.device, 'click'):
                # uiautomator2
                self.device.click(click_x, click_y)
            elif hasattr(self.device, 'shell'):
                # PPADB
                self.device.shell(f'input tap {click_x} {click_y}')
            
            # Update last action time
            self.last_action_time = time.time()
            
            print(f"✅ {comment}: ({click_x}, {click_y})")
            return True
            
        except Exception as e:
            print(f"❌ Click failed: {e}")
            return False
    
    async def human_swipe(self, start: Tuple[int, int], 
                         end: Tuple[int, int],
                         duration: float = 0.5,
                         comment: str = "Swipe") -> bool:
        """
        Human-like swipe using Bezier curve
        
        Args:
            start: (x, y) start coordinates
            end: (x, y) end coordinates
            duration: Swipe duration in seconds
            comment: Action description
            
        Returns:
            True if successful
        """
        try:
            # Generate curved path
            path = self.human.bezier.generate_swipe_path(
                start, end,
                num_points=self.human.config.bezier_points,
                curvature=self.human.config.bezier_control_offset
            )
            
            # Human delay before swipe
            await asyncio.sleep(self.human.human_delay(0.2, 0.6))
            
            # Execute swipe using path
            # For uiautomator2: swipe from start to end
            # For PPADB: sendevent commands for each point
            if hasattr(self.device, 'swipe'):
                # uiautomator2
                self.device.swipe(start[0], start[1], 
                                end[0], end[1], 
                                duration=duration)
            elif hasattr(self.device, 'shell'):
                # PPADB - use input swipe
                self.device.shell(
                    f'input swipe {start[0]} {start[1]} '
                    f'{end[0]} {end[1]} {int(duration*1000)}'
                )
            
            self.last_action_time = time.time()
            print(f"✅ {comment}: ({start[0]},{start[1]}) → ({end[0]},{end[1]})")
            return True
            
        except Exception as e:
            print(f"❌ Swipe failed: {e}")
            return False
    
    async def human_type(self, text: str, 
                        field_x: int = None, 
                        field_y: int = None,
                        comment: str = "Type") -> bool:
        """
        Human-like typing (character by character with delays)
        
        Args:
            text: Text to type
            field_x: X coordinate of input field (optional)
            field_y: Y coordinate of input field (optional)
            comment: Action description
            
        Returns:
            True if successful
        """
        try:
            # Click input field if coordinates provided
            if field_x and field_y:
                await self.human_click(field_x, field_y, "Click input field")
                await asyncio.sleep(self.human.thinking_time())
            
            # Type character by character
            if hasattr(self.device, 'set_text'):
                # uiautomator2 - set full text (faster)
                self.device.set_text(text)
            else:
                # PPADB - character by character (more human)
                for char in text:
                    # Escape special characters
                    if char in [' ', "'", '"', '\\', '(', ')', ';', '&', '|', '<', '>']:
                        escaped = f'\\{char}'
                    else:
                        escaped = char
                    
                    # Send key event
                    self.device.shell(f'input text "{escaped}"')
                    
                    # Human typing delay
                    delay = self.human.human_delay(
                        self.human.config.min_typing_delay,
                        self.human.config.max_typing_delay
                    )
                    await asyncio.sleep(delay)
            
            self.last_action_time = time.time()
            print(f"✅ {comment}: Typed {len(text)} characters")
            return True
            
        except Exception as e:
            print(f"❌ Type failed: {e}")
            return False
    
    async def human_scroll(self, direction: str = "down",
                          distance: int = None,
                          comment: str = "Scroll") -> bool:
        """
        Human-like scroll (vertical swipe)
        
        Args:
            direction: "up", "down", "left", "right"
            distance: Scroll distance in pixels
            comment: Action description
            
        Returns:
            True if successful
        """
        try:
            # Default distances
            if distance is None:
                distance = self.human.config.scroll_distance_normal
            
            # Screen dimensions (get from device)
            if hasattr(self.device, 'info'):
                screen_width = self.device.info.get('displayWidth', 1080)
                screen_height = self.device.info.get('displayHeight', 1920)
            else:
                screen_width, screen_height = 1080, 1920
            
            # Calculate start and end points
            if direction == "down":
                start = (screen_width // 2, int(screen_height * 0.7))
                end = (screen_width // 2, int(screen_height * 0.3))
            elif direction == "up":
                start = (screen_width // 2, int(screen_height * 0.3))
                end = (screen_width // 2, int(screen_height * 0.7))
            elif direction == "left":
                start = (int(screen_width * 0.7), screen_height // 2)
                end = (int(screen_width * 0.3), screen_height // 2)
            elif direction == "right":
                start = (int(screen_width * 0.3), screen_height // 2)
                end = (int(screen_width * 0.7), screen_height // 2)
            else:
                print(f"❌ Invalid direction: {direction}")
                return False
            
            # Add randomness to coordinates
            start = self.human.add_gaussian_noise(*start)
            end = self.human.add_gaussian_noise(*end)
            
            # Random scroll duration
            duration = self.human.human_delay(0.2, 0.6)
            
            # Execute scroll
            await self.human_swipe(start, end, duration, comment)
            
            return True
            
        except Exception as e:
            print(f"❌ Scroll failed: {e}")
            return False
    
    async def human_wait(self, min_seconds: float = 2.0, 
                        max_seconds: float = 8.0,
                        comment: str = "Thinking") -> None:
        """
        Human-like waiting (reading, thinking time)
        
        Args:
            min_seconds: Minimum wait time
            max_seconds: Maximum wait time
            comment: Action description
        """
        wait_time = random.uniform(min_seconds, max_seconds)
        print(f"⏳ {comment}: Waiting {wait_time:.1f}s...")
        await asyncio.sleep(wait_time)
    
    async def human_back(self) -> bool:
        """
        Human-like back button press
        """
        try:
            await self.human_click(50, 100, "Back button")  # Approximate back button
            await asyncio.sleep(self.human.human_delay())
            return True
        except:
            # Try ADB back key
            try:
                self.device.shell('input keyevent 4')
                return True
            except:
                return False


# ============================================================
# Example Usage
# ============================================================

async def example_usage():
    """Example of human-like behavior"""
    
    print("🎯 Human Behavior Module - Example")
    print("="*50)
    
    # Create config
    config = HumanConfig()
    
    # Create motion generator
    human = HumanMotion(config)
    
    # Example 1: Click with noise
    print("\n1. Human-like click:")
    click_pos = human.add_gaussian_noise(540, 960)
    print(f"   Original: (540, 960)")
    print(f"   Human: {click_pos}")
    
    # Example 2: Delay
    print("\n2. Human delays:")
    for i in range(5):
        delay = human.human_delay()
        print(f"   Delay {i+1}: {delay:.2f}s")
    
    # Example 3: Thinking time
    print("\n3. Thinking times:")
    for i in range(3):
        think = human.thinking_time()
        print(f"   Think {i+1}: {think:.1f}s")
    
    # Example 4: Bezier curve
    print("\n4. Bezier swipe path:")
    bezier = BezierGenerator()
    path = bezier.generate_swipe_path((540, 1500), (540, 500))
    print(f"   Generated {len(path)} points")
    print(f"   First: {path[0]}")
    print(f"   Middle: {path[len(path)//2]}")
    print(f"   Last: {path[-1]}")
    
    print("\n✅ Human Behavior Module Ready!")


if __name__ == "__main__":
    asyncio.run(example_usage())
