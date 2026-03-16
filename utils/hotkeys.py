"""
Global hotkey listener using ``pynput``.

Registers system-wide keyboard shortcuts for controlling the recorder
without needing the GUI window to be focused.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from pynput import keyboard


class HotkeyManager:
    """
    Manages global hotkeys for the screen recorder.

    Default bindings
    ----------------
    * ``Ctrl + Shift + R`` → toggle start / stop recording
    * ``Ctrl + Shift + P`` → toggle pause / resume

    Parameters
    ----------
    on_toggle_record : callable
        Called when the start/stop hotkey is pressed.
    on_toggle_pause : callable
        Called when the pause/resume hotkey is pressed.
    """

    def __init__(
        self,
        on_toggle_record: Optional[Callable[[], None]] = None,
        on_toggle_pause: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_toggle_record = on_toggle_record
        self._on_toggle_pause = on_toggle_pause

        self._listener: Optional[keyboard.Listener] = None
        self._current_keys: set = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start listening for global hotkeys."""
        if self._listener is not None:
            return

        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        """Stop listening for global hotkeys."""
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    # ------------------------------------------------------------------
    # Internal event handlers
    # ------------------------------------------------------------------

    def _on_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        """Track pressed keys and fire hotkey callbacks."""
        with self._lock:
            self._current_keys.add(self._normalize_key(key))
            self._check_hotkeys()

    def _on_release(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        """Remove released keys from the active set."""
        with self._lock:
            self._current_keys.discard(self._normalize_key(key))

    def _check_hotkeys(self) -> None:
        """Check if any registered hotkey combo is active."""
        keys = self._current_keys

        # Ctrl + Shift + R → toggle record
        if self._has_combo(keys, "ctrl", "shift", "r"):
            if self._on_toggle_record:
                threading.Thread(
                    target=self._on_toggle_record, daemon=True
                ).start()
            self._current_keys.clear()

        # Ctrl + Shift + P → toggle pause
        elif self._has_combo(keys, "ctrl", "shift", "p"):
            if self._on_toggle_pause:
                threading.Thread(
                    target=self._on_toggle_pause, daemon=True
                ).start()
            self._current_keys.clear()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_key(key: keyboard.Key | keyboard.KeyCode) -> str:
        """normalise a key to a lowercase string for comparison."""
        if isinstance(key, keyboard.Key):
            name = key.name  # e.g. "ctrl_l", "shift"
            # Normalise left/right modifiers
            for mod in ("ctrl", "shift", "alt"):
                if name.startswith(mod):
                    return mod
            return name
        elif isinstance(key, keyboard.KeyCode):
            if key.char is not None:
                return key.char.lower()
            # vk-based fallback
            return str(key.vk) if key.vk else ""
        return ""

    @staticmethod
    def _has_combo(keys: set, *required: str) -> bool:
        """Return True if all *required* keys are in the active set."""
        return all(r in keys for r in required)


class KeyPressOverlay:
    """
    Tracks the last few key presses so they can be rendered as an overlay
    on the recorded video.

    The GUI reads ``recent_keys`` to display a transparent overlay text.
    """

    def __init__(self, max_display: int = 5) -> None:
        self.max_display = max_display
        self._recent: list[str] = []
        self._lock = threading.Lock()
        self._listener: Optional[keyboard.Listener] = None

    def start(self) -> None:
        self._listener = keyboard.Listener(on_press=self._on_press)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None

    @property
    def recent_keys(self) -> list[str]:
        with self._lock:
            return list(self._recent)

    def _on_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        label = ""
        if isinstance(key, keyboard.Key):
            label = key.name.capitalize()
        elif isinstance(key, keyboard.KeyCode) and key.char:
            label = key.char
        if not label:
            return
        with self._lock:
            self._recent.append(label)
            if len(self._recent) > self.max_display:
                self._recent.pop(0)
