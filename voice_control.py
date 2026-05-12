"""
Voice Control Module - JARVIS GOD MODE
Real-time voice commands with Faster-Whisper

Features:
- Faster-Whisper (local, fast)
- Hotword detection ("Jarvis")
- Command parsing
- Real-time response
- Voice feedback (edge-tts)
- Hindi/Hinglish support

Author: MMB Jarvis Team
Version: 4.0
"""

import asyncio
import time
from typing import Optional, Dict, List, Callable
from dataclasses import dataclass
from enum import Enum

from console_util import boot_print

# Voice libraries
try:
    from faster_whisper import WhisperModel
    boot_print("✅ Faster-Whisper available")
except ImportError:
    boot_print("⚠️  Faster-Whisper not installed. Run: pip install faster-whisper")
    WhisperModel = None

try:
    import edge_tts
    boot_print("✅ edge-tts available")
except ImportError:
    boot_print("⚠️  edge-tts not installed. Run: pip install edge-tts")
    edge_tts = None

try:
    import pyaudio
    boot_print("✅ PyAudio available")
except ImportError:
    boot_print("⚠️  PyAudio not installed. Run: pip install pyaudio")
    pyaudio = None


# ============================================================
# Configuration
# ============================================================

@dataclass
class VoiceConfig:
    """Voice control configuration"""
    
    # Whisper settings
    whisper_model: str = "base"  # tiny, base, small, medium, large
    whisper_device: str = "cpu"  # cpu or cuda
    whisper_language: str = "en"  # en, hi (Hindi)
    
    # Hotword settings
    hotword: str = "jarvis"
    hotword_threshold: float = 0.85
    
    # TTS settings
    tts_voice: str = "en-US-GuyNeural"  # Male voice
    tts_rate: str = "+0%"  # Speed
    
    # Audio settings
    sample_rate: int = 16000
    chunk_size: int = 1024
    
    # Response settings
    response_language: str = "en"  # en or hi
    enable_sound_effects: bool = True


# ============================================================
# Command Types
# ============================================================

class CommandType(Enum):
    DEVICE_CONTROL = "device_control"
    YOUTUBE_ACTION = "youtube_action"
    PROXY_ACTION = "proxy_action"
    SYSTEM_COMMAND = "system_command"
    QUERY = "query"
    UNKNOWN = "unknown"


@dataclass
class ParsedCommand:
    """Parsed voice command"""
    command_type: CommandType
    action: str
    parameters: Dict = None
    device_serial: str = None
    confidence: float = 0.0
    raw_text: str = ""


# ============================================================
# Speech Recognizer
# ============================================================

class SpeechRecognizer:
    """
    Real-time speech recognition using Faster-Whisper
    """
    
    def __init__(self, config: VoiceConfig = None):
        self.config = config or VoiceConfig()
        self.model = None
        self.is_listening = False
    
    async def initialize(self):
        """Initialize Whisper model"""
        try:
            if WhisperModel:
                print(f"🎤 Loading Whisper model: {self.config.whisper_model}")
                self.model = WhisperModel(
                    self.config.whisper_model,
                    device=self.config.whisper_device,
                    compute_type="int8"  # Fast inference
                )
                print("✅ Whisper model loaded")
            else:
                print("❌ Whisper not available")
        except Exception as e:
            print(f"❌ Failed to load Whisper: {e}")
    
    async def transcribe_audio(self, audio_data: bytes) -> Optional[str]:
        """
        Transcribe audio data to text
        
        Args:
            audio_data: Raw audio bytes
            
        Returns:
            Transcribed text
        """
        try:
            if not self.model:
                return None
            
            # Transcribe
            segments, info = self.model.transcribe(
                audio_data,
                language=self.config.whisper_language,
                beam_size=5
            )
            
            # Combine segments
            text = " ".join([segment.text for segment in segments])
            
            return text.strip()
            
        except Exception as e:
            print(f"❌ Transcription failed: {e}")
            return None
    
    def detect_hotword(self, text: str) -> bool:
        """
        Check if hotword is present in text
        
        Args:
            text: Transcribed text
            
        Returns:
            True if hotword detected
        """
        if not text:
            return False
        
        text_lower = text.lower()
        return self.config.hotword.lower() in text_lower


# ============================================================
# Text-to-Speech
# ============================================================

class TextToSpeech:
    """
    Text-to-speech using edge-tts (Microsoft)
    """
    
    def __init__(self, config: VoiceConfig = None):
        self.config = config or VoiceConfig()
    
    async def speak(self, text: str, output_file: str = "response.mp3") -> bool:
        """
        Convert text to speech
        
        Args:
            text: Text to speak
            output_file: Output audio file
            
        Returns:
            True if successful
        """
        try:
            if not edge_tts:
                print("❌ edge-tts not available")
                return False
            
            # Create communicate object
            communicate = edge_tts.Communicate(
                text=text,
                voice=self.config.tts_voice,
                rate=self.config.tts_rate
            )
            
            # Save to file
            await communicate.save(output_file)
            
            print(f"✅ TTS generated: {output_file}")
            return True
            
        except Exception as e:
            print(f"❌ TTS failed: {e}")
            return False
    
    async def play_audio(self, audio_file: str) -> bool:
        """
        Play audio file
        
        Args:
            audio_file: Path to audio file
            
        Returns:
            True if successful
        """
        try:
            # Use pygame or system player
            import subprocess
            subprocess.run(["start", audio_file], shell=True)
            return True
        except Exception as e:
            print(f"❌ Audio playback failed: {e}")
            return False


# ============================================================
# Command Parser
# ============================================================

class CommandParser:
    """
    Parse transcribed text into structured commands
    """
    
    def __init__(self):
        self.commands = self._load_command_patterns()
    
    def _load_command_patterns(self) -> Dict[str, Dict]:
        """Load command patterns"""
        return {
            # Device control
            "start_all": {
                "patterns": ["start all", "start automation", "shuru karo", "start karo"],
                "type": CommandType.SYSTEM_COMMAND,
                "action": "start_automation"
            },
            "stop_all": {
                "patterns": ["stop all", "stop automation", "band karo", "rok do"],
                "type": CommandType.SYSTEM_COMMAND,
                "action": "stop_automation"
            },
            "scan_devices": {
                "patterns": ["scan devices", "find phones", "devices dikhao", "scan karo"],
                "type": CommandType.SYSTEM_COMMAND,
                "action": "scan_devices"
            },
            
            # YouTube actions
            "youtube_like": {
                "patterns": ["like video", "like karo", "thumb up"],
                "type": CommandType.YOUTUBE_ACTION,
                "action": "like"
            },
            "youtube_subscribe": {
                "patterns": ["subscribe", "subscribe karo", "follow karo"],
                "type": CommandType.YOUTUBE_ACTION,
                "action": "subscribe"
            },
            "youtube_comment": {
                "patterns": ["comment", "comment karo", "comment likho"],
                "type": CommandType.YOUTUBE_ACTION,
                "action": "comment"
            },
            "youtube_search": {
                "patterns": ["search", "search karo", "dhundo"],
                "type": CommandType.YOUTUBE_ACTION,
                "action": "search"
            },
            
            # Proxy actions
            "rotate_proxy": {
                "patterns": ["rotate proxy", "proxy change karo", "ip change"],
                "type": CommandType.PROXY_ACTION,
                "action": "rotate_proxy"
            },
            "check_proxy": {
                "patterns": ["check proxy", "proxy status", "proxy check karo"],
                "type": CommandType.PROXY_ACTION,
                "action": "check_proxy"
            },
            
            # System commands
            "screenshot": {
                "patterns": ["screenshot", "screenshot lo", "photo lo"],
                "type": CommandType.DEVICE_CONTROL,
                "action": "screenshot"
            },
            "status": {
                "patterns": ["status", "status batao", "kya chal raha"],
                "type": CommandType.QUERY,
                "action": "get_status"
            }
        }
    
    def parse_command(self, text: str) -> ParsedCommand:
        """
        Parse text into command
        
        Args:
            text: Transcribed text
            
        Returns:
            ParsedCommand object
        """
        text_lower = text.lower()
        
        # Remove hotword
        if "jarvis" in text_lower:
            text_lower = text_lower.replace("jarvis", "").strip()
        
        # Match patterns
        for cmd_name, cmd_data in self.commands.items():
            for pattern in cmd_data["patterns"]:
                if pattern in text_lower:
                    return ParsedCommand(
                        command_type=cmd_data["type"],
                        action=cmd_data["action"],
                        confidence=0.9,
                        raw_text=text
                    )
        
        # No match
        return ParsedCommand(
            command_type=CommandType.UNKNOWN,
            action="unknown",
            confidence=0.0,
            raw_text=text
        )


# ============================================================
# Jarvis Voice Interface
# ============================================================

class JarvisVoice:
    """
    Complete Jarvis voice interface
    Combines recognition, parsing, and response
    """
    
    def __init__(self, config: VoiceConfig = None):
        self.config = config or VoiceConfig()
        self.recognizer = SpeechRecognizer(self.config)
        self.tts = TextToSpeech(self.config)
        self.parser = CommandParser()
        
        # Callbacks for commands
        self.command_handlers: Dict[str, Callable] = {}
        
        # State
        self.is_active = False
    
    async def initialize(self):
        """Initialize all components"""
        await self.recognizer.initialize()
        print("✅ Jarvis Voice initialized")
    
    def register_handler(self, action: str, handler: Callable):
        """
        Register command handler
        
        Args:
            action: Action name
            handler: Handler function
        """
        self.command_handlers[action] = handler
        print(f"✅ Registered handler for: {action}")
    
    async def process_command(self, text: str) -> Optional[Dict]:
        """
        Process voice command
        
        Args:
            text: Transcribed text
            
        Returns:
            Command result
        """
        # Parse command
        parsed = self.parser.parse_command(text)
        
        print(f"🎯 Parsed command: {parsed.action}")
        print(f"   Type: {parsed.command_type}")
        print(f"   Confidence: {parsed.confidence:.2f}")
        
        # Execute command
        if parsed.action in self.command_handlers:
            try:
                handler = self.command_handlers[parsed.action]
                result = await handler(parsed)
                
                # Generate response
                response = self._generate_response(parsed, result)
                
                # Speak response
                await self.tts.speak(response)
                
                return result
                
            except Exception as e:
                error_msg = f"Command failed: {e}"
                print(f"❌ {error_msg}")
                
                # Speak error
                await self.tts.speak("Sorry sir, command failed")
                
                return {"error": str(e)}
        else:
            # No handler
            response = "Sorry sir, I don't know that command"
            await self.tts.speak(response)
            return {"error": "No handler"}
    
    def _generate_response(self, command: ParsedCommand, result: Dict) -> str:
        """
        Generate natural language response
        
        Args:
            command: Parsed command
            result: Command result
            
        Returns:
            Response text
        """
        if command.command_type == CommandType.SYSTEM_COMMAND:
            if command.action == "start_automation":
                return "Starting automation on all devices, sir"
            elif command.action == "stop_automation":
                return "Stopping all automation, sir"
            elif command.action == "scan_devices":
                device_count = result.get("device_count", 0)
                return f"Found {device_count} devices, sir"
        
        elif command.command_type == CommandType.YOUTUBE_ACTION:
            return "YouTube action completed, sir"
        
        elif command.command_type == CommandType.QUERY:
            if command.action == "get_status":
                return "All systems operational, sir"
        
        return "Command executed, sir"
    
    async def listen_once(self) -> Optional[str]:
        """
        Listen for single command
        
        Returns:
            Transcribed text
        """
        print("🎤 Listening... (say 'Jarvis' to activate)")
        
        # This is a simplified version
        # Real implementation would use PyAudio to capture microphone
        
        # For now, simulate with input
        text = input("Enter command (or 'quit'): ")
        
        if text.lower() == 'quit':
            return None
        
        return text
    
    async def listen_loop(self):
        """
        Continuous listening loop
        """
        self.is_active = True
        print("🎤 Jarvis voice activated (Press Ctrl+C to stop)")
        
        while self.is_active:
            try:
                # Listen for command
                text = await self.listen_once()
                
                if text is None:
                    break
                
                # Check for hotword
                if self.recognizer.detect_hotword(text):
                    print(f"✅ Hotword detected: {text}")
                    
                    # Process command
                    await self.process_command(text)
                else:
                    print(f"⏭️ No hotword detected: {text}")
                
            except KeyboardInterrupt:
                print("\n⏹️ Stopping voice interface")
                self.is_active = False
                break
            except Exception as e:
                print(f"❌ Voice loop error: {e}")
                await asyncio.sleep(1)


# ============================================================
# Example Usage
# ============================================================

async def example_handler(command: ParsedCommand) -> Dict:
    """Example command handler"""
    print(f"Executing: {command.action}")
    return {"success": True, "action": command.action}


async def example_usage():
    """Example of Jarvis voice"""
    
    print("🎯 Jarvis Voice Control - Example")
    print("="*50)
    
    # Create Jarvis voice
    jarvis = JarvisVoice()
    await jarvis.initialize()
    
    # Register handlers
    jarvis.register_handler("start_automation", example_handler)
    jarvis.register_handler("stop_automation", example_handler)
    jarvis.register_handler("scan_devices", example_handler)
    
    # Test command processing
    print("\n🧪 Testing commands:")
    
    test_commands = [
        "Jarvis start automation",
        "Jarvis stop all",
        "Jarvis scan devices",
        "Jarvis like video"
    ]
    
    for cmd in test_commands:
        print(f"\nTesting: '{cmd}'")
        await jarvis.process_command(cmd)
    
    print("\n✅ Jarvis Voice Ready!")


if __name__ == "__main__":
    asyncio.run(example_usage())
