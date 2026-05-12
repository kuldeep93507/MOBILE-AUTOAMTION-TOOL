"""
Android KeyEvent codes for: adb shell input keyevent <code>
No screen coordinates — works when the focused app / system handles the key.

Refs: android.view.KeyEvent (AOSP). Some OEMs remap behavior.
"""

# Navigation & DPAD
KEYCODE_HOME = 3
KEYCODE_BACK = 4
KEYCODE_DPAD_UP = 19
KEYCODE_DPAD_DOWN = 20
KEYCODE_DPAD_LEFT = 21
KEYCODE_DPAD_RIGHT = 22
KEYCODE_DPAD_CENTER = 23

# Volume & mute
KEYCODE_VOLUME_UP = 24
KEYCODE_VOLUME_DOWN = 25
KEYCODE_VOLUME_MUTE = 164

# Power / camera
KEYCODE_POWER = 26

# Enter / search / menu
KEYCODE_ENTER = 66
KEYCODE_SEARCH = 84
KEYCODE_MENU = 82

# Media (headset / system media session)
KEYCODE_MEDIA_PLAY_PAUSE = 85
KEYCODE_MEDIA_STOP = 86
KEYCODE_MEDIA_NEXT = 87
KEYCODE_MEDIA_PREVIOUS = 88

# Recents
KEYCODE_APP_SWITCH = 187

# Notifications shade (may vary by OEM)
KEYCODE_NOTIFICATION = 83


def shell_input_keyevent(keycode: int) -> str:
    """Fragment for `adb shell` — use with execute_adb_command(..., this, label)."""
    return f"input keyevent {int(keycode)}"
