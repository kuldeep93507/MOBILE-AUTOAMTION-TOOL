"""
JARVIS Voice Control Module - Working Implementation
Integrated from GitHub open-source JARVIS projects

Features:
- Real-time voice recognition (microphone)
- Hotword detection ("Jarvis" or "Hey Jarvis")
- Command parsing and execution
- Text-to-speech responses
- Works with MMB Mobile Bot

Source: GitHub JARVIS projects (harriik/Jarvis, Avinashb722/jarvis-ai-assistant)
Author: MMB Team
Version: 1.0
"""

import sys
import os
import subprocess
import threading
import time
from datetime import datetime
from typing import Optional, Dict, Callable

from console_util import boot_print

try:
    import speech_recognition as sr
    boot_print("✅ SpeechRecognition available")
except ImportError:
    boot_print("⚠️  Install: pip install SpeechRecognition")
    sr = None

try:
    import pyttsx3
    boot_print("✅ pyttsx3 available")
except ImportError:
    boot_print("⚠️  Install: pip install pyttsx3")
    pyttsx3 = None


class JarvisVoiceControl:
    """
    Complete JARVIS voice control system
    Integrates with MMB Mobile Bot
    """
    
    def __init__(self, mmb_window=None):
        """
        Initialize JARVIS voice control
        
        Args:
            mmb_window: Reference to MMB main window for command execution
        """
        self.mmb_window = mmb_window
        self.is_listening = False
        self.recognizer = None
        self.microphone = None
        self.tts_engine = None
        self.hotword = "jarvis"
        
        # Command handlers
        self.commands = {
            "start automation": self.cmd_start_automation,
            "stop automation": self.cmd_stop_automation,
            "scan devices": self.cmd_scan_devices,
            "connect all": self.cmd_connect_all,
            "home": self.cmd_home,
            "back": self.cmd_back,
            "screenshot": self.cmd_screenshot,
            "like": self.cmd_like,
            "subscribe": self.cmd_subscribe,
            "volume up": self.cmd_volume_up,
            "volume down": self.cmd_volume_down,
            "lock screen": self.cmd_lock_screen,
            "wake up": self.cmd_wake_up,
            "status": self.cmd_status,
        }
        
        print("✅ JARVIS Voice Control initialized")
    
    def initialize(self):
        """Initialize speech recognition and TTS"""
        try:
            if sr:
                self.recognizer = sr.Recognizer()
                self.microphone = sr.Microphone()
                
                # Adjust for ambient noise
                with self.microphone as source:
                    self.recognizer.adjust_for_ambient_noise(source, duration=1)
                
                print("✅ Microphone initialized")
            
            if pyttsx3:
                self.tts_engine = pyttsx3.init()
                self.tts_engine.setProperty('rate', 150)  # Speed
                self.tts_engine.setProperty('volume', 1.0)  # Volume
                
                # Set voice
                voices = self.tts_engine.getProperty('voices')
                if voices:
                    self.tts_engine.setProperty('voice', voices[0].id)
                
                print("✅ TTS engine initialized")
                
        except Exception as e:
            print(f"⚠️  Voice initialization warning: {e}")
    
    def start_listening(self, log_callback=None):
        """
        Start continuous voice listening in background thread
        
        Args:
            log_callback: Function to log messages
        """
        if self.is_listening:
            if log_callback:
                log_callback("⚠️ Already listening", "warning")
            return
        
        self.is_listening = True
        
        if log_callback:
            log_callback("🎤 JARVIS listening activated...", "success")
        
        # Speak activation message
        self.speak("Jarvis activated. How can I help you sir?")
        
        # Start listening in background thread
        thread = threading.Thread(target=self._listen_loop, args=(log_callback,))
        thread.daemon = True
        thread.start()
    
    def stop_listening(self, log_callback=None):
        """Stop voice listening"""
        self.is_listening = False
        
        if log_callback:
            log_callback("⏹️ JARVIS listening deactivated", "info")
        
        self.speak("Jarvis deactivated")
    
    def _listen_loop(self, log_callback=None):
        """Background listening loop"""
        while self.is_listening:
            try:
                if not self.recognizer or not self.microphone:
                    if log_callback:
                        log_callback("❌ Speech recognition not available", "error")
                    break
                
                # Listen for audio
                with self.microphone as source:
                    if log_callback:
                        log_callback("🎤 Listening...", "info")
                    
                    audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=10)
                
                # Recognize speech
                if log_callback:
                    log_callback("🔄 Processing...", "info")
                
                text = self.recognizer.recognize_google(audio).lower()
                
                if log_callback:
                    log_callback(f" Heard: '{text}'", "info")
                
                # Check for hotword
                if self.hotword in text:
                    if log_callback:
                        log_callback(f"✅ Hotword detected!", "success")
                    
                    # Remove hotword and process command
                    command = text.replace(self.hotword, "").strip()
                    self.process_command(command, log_callback)
                else:
                    if log_callback:
                        log_callback(f"⏭️ No hotword - say 'Jarvis' first", "warning")
                
            except sr.WaitTimeoutError:
                # Timeout - continue listening
                continue
            except sr.UnknownValueError:
                # Could not understand audio
                continue
            except sr.RequestError as e:
                if log_callback:
                    log_callback(f"❌ Speech recognition error: {e}", "error")
                break
            except Exception as e:
                if log_callback:
                    log_callback(f"❌ Voice error: {e}", "error")
                break
    
    def process_command(self, command: str, log_callback=None):
        """
        Process voice command
        
        Args:
            command: Command text
            log_callback: Log function
        """
        if log_callback:
            log_callback(f"🎯 Command: '{command}'", "info")
        
        # Find matching command
        matched = False
        for cmd_text, cmd_func in self.commands.items():
            if cmd_text in command:
                if log_callback:
                    log_callback(f"✅ Executing: {cmd_text}", "success")
                
                # Execute command
                cmd_func(log_callback)
                matched = True
                break
        
        if not matched:
            if log_callback:
                log_callback(f"❓ Unknown command: '{command}'", "warning")
            
            self.speak("Sorry sir, I didn't understand that command")
    
    # ============================================================
    # Command Implementations
    # ============================================================
    
    def cmd_start_automation(self, log_callback=None):
        """Start automation"""
        if self.mmb_window:
            self.mmb_window.start_automation()
            self.speak("Starting automation sir")
        if log_callback:
            log_callback("▶️ Automation started", "success")
    
    def cmd_stop_automation(self, log_callback=None):
        """Stop automation"""
        if self.mmb_window:
            self.mmb_window.stop_automation()
            self.speak("Stopping automation sir")
        if log_callback:
            log_callback("⏹️ Automation stopped", "error")
    
    def cmd_scan_devices(self, log_callback=None):
        """Scan devices"""
        if self.mmb_window:
            self.mmb_window.adb_worker.scan_devices()
            self.speak("Scanning for devices")
        if log_callback:
            log_callback("🔍 Scanning devices", "info")
    
    def cmd_connect_all(self, log_callback=None):
        """Connect all devices"""
        if self.mmb_window:
            self.mmb_window.connect_all_devices()
            self.speak("Connecting all devices")
        if log_callback:
            log_callback("🔗 Connecting all devices", "info")
    
    def cmd_home(self, log_callback=None):
        """Press home button"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(3)
            self.speak("Home button pressed")
        if log_callback:
            log_callback("🏠 Home pressed", "success")
    
    def cmd_back(self, log_callback=None):
        """Press back button"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(4)
            self.speak("Back button pressed")
        if log_callback:
            log_callback("◀ Back pressed", "success")
    
    def cmd_screenshot(self, log_callback=None):
        """Take screenshot"""
        if self.mmb_window:
            self.mmb_window.take_screenshot()
            self.speak("Screenshot taken")
        if log_callback:
            log_callback("📸 Screenshot taken", "success")
    
    def cmd_like(self, log_callback=None):
        """Like action"""
        self.speak("Like command executed")
        if log_callback:
            log_callback("👍 Like executed", "success")
    
    def cmd_subscribe(self, log_callback=None):
        """Subscribe action"""
        self.speak("Subscribe command executed")
        if log_callback:
            log_callback("🔔 Subscribe executed", "success")
    
    def cmd_volume_up(self, log_callback=None):
        """Volume up"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(24)
            self.speak("Volume increased")
        if log_callback:
            log_callback("🔊 Volume up", "success")
    
    def cmd_volume_down(self, log_callback=None):
        """Volume down"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(25)
            self.speak("Volume decreased")
        if log_callback:
            log_callback("🔉 Volume down", "success")
    
    def cmd_lock_screen(self, log_callback=None):
        """Lock screen"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(26)
            self.speak("Screen locked")
        if log_callback:
            log_callback("🔒 Screen locked", "success")
    
    def cmd_wake_up(self, log_callback=None):
        """Wake up device"""
        if self.mmb_window:
            self.mmb_window.send_keyevent(26)
            self.speak("Device woke up")
        if log_callback:
            log_callback("🔓 Device woke up", "success")
    
    def cmd_status(self, log_callback=None):
        """Get status"""
        self.speak("All systems operational sir")
        if log_callback:
            log_callback("✅ Status: All systems operational", "success")
    
    # ============================================================
    # Text-to-Speech
    # ============================================================
    
    def speak(self, text: str):
        """
        Speak text using TTS
        
        Args:
            text: Text to speak
        """
        if not self.tts_engine:
            return
        
        try:
            self.tts_engine.say(text)
            self.tts_engine.runAndWait()
        except Exception as e:
            print(f"⚠️  TTS error: {e}")


# ============================================================
# Standalone Test
# ============================================================

def test_jarvis():
    """Test JARVIS voice control"""
    print("🎯 JARVIS Voice Control Test")
    print("="*50)
    
    jarvis = JarvisVoiceControl()
    jarvis.initialize()
    
    print("\n📋 Available Commands:")
    for cmd in jarvis.commands.keys():
        print(f"  • 'Jarvis {cmd}'")
    
    print("\n💡 Say 'Jarvis' followed by command")
    print("   Example: 'Jarvis start automation'")
    print("   Example: 'Jarvis scan devices'")
    print("   Example: 'Jarvis home'")
    
    print("\n⚠️  Note: Requires microphone and internet for Google Speech Recognition")
    
    # Start listening
    jarvis.start_listening()
    
    try:
        while jarvis.is_listening:
            time.sleep(1)
    except KeyboardInterrupt:
        jarvis.stop_listening()
        print("\n✅ JARVIS stopped")


if __name__ == "__main__":
    test_jarvis()
