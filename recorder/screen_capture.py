"""
Screen capture module using mss for fast, cross-platform screen grabbing.

Supports full-screen, specific monitor, and custom region capture with
optional mouse-click highlights and webcam overlay via OpenCV.
"""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass, field
from typing import Optional

import cv2
import mss
import mss.tools
import numpy as np
from pynput import mouse


@dataclass
class CaptureRegion:
    """Defines the region of the screen to capture."""
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0

    def to_mss_monitor(self) -> dict:
        """Convert to mss monitor dict format."""
        return {
            "left": self.x,
            "top": self.y,
            "width": self.width,
            "height": self.height,
        }


class ScreenCapture:
    """
    High-performance screen capture using the ``mss`` library.

    Parameters
    ----------
    fps : int
        Target frames per second (15, 30, or 60).
    monitor_index : int
        Which monitor to capture (0 = all monitors combined).
    region : CaptureRegion | None
        If provided, capture only this sub-region.
    mouse_highlight : bool
        Draw a coloured circle at each mouse-click position.
    webcam_overlay : bool
        Overlay webcam feed in a corner of the frame.
    """

    def __init__(
        self,
        fps: int = 30,
        monitor_index: int = 1,
        region: Optional[CaptureRegion] = None,
        mouse_highlight: bool = False,
        webcam_overlay: bool = False,
    ) -> None:
        self.fps = fps
        self.monitor_index = monitor_index
        self.region = region
        self.mouse_highlight = mouse_highlight
        self.webcam_overlay = webcam_overlay

        self._sct: Optional[mss.mss] = None
        self._webcam_cap: Optional[cv2.VideoCapture] = None
        self._click_positions: list[tuple[int, int, float]] = []
        self._mouse_listener: Optional[mouse.Listener] = None

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    @staticmethod
    def list_monitors() -> list[dict]:
        """Return list of available monitors (mss format)."""
        with mss.mss() as sct:
            return list(sct.monitors)

    @property
    def frame_interval(self) -> float:
        """Seconds between frames for the configured FPS."""
        return 1.0 / self.fps

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Initialise optional peripherals (mouse listener, webcam).

        Note: The mss context is created lazily in grab_frame() so that
        it is always used on the same thread that calls grab — this avoids
        the thread-local 'bmp' attribute error on Windows.
        """
        if self.mouse_highlight:
            self._start_mouse_listener()

        if self.webcam_overlay:
            self._webcam_cap = cv2.VideoCapture(0)
            if not self._webcam_cap.isOpened():
                self._webcam_cap = None

    def stop(self) -> None:
        """Release all resources."""
        if self._sct is not None:
            self._sct.close()
            self._sct = None

        if self._mouse_listener is not None:
            self._mouse_listener.stop()
            self._mouse_listener = None

        if self._webcam_cap is not None:
            self._webcam_cap.release()
            self._webcam_cap = None

    # ------------------------------------------------------------------
    # Frame grabbing
    # ------------------------------------------------------------------

    def grab_frame(self) -> np.ndarray:
        """
        Capture a single frame and return it as a BGR numpy array.

        The array shape is ``(height, width, 3)`` — ready for OpenCV /
        FFmpeg consumption.

        A fresh ``mss`` context is created per-call so that it always
        runs on the calling thread (avoids Windows thread-local errors).
        """
        with mss.mss() as sct:
            # Determine capture area
            if self.region is not None:
                monitor = self.region.to_mss_monitor()
            else:
                monitor = sct.monitors[self.monitor_index]

            # Grab raw pixels (BGRA)
            shot = sct.grab(monitor)
            frame = np.array(shot, dtype=np.uint8)

        # BGRA → BGR
        frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)

        # Optional overlays
        if self.mouse_highlight:
            frame = self._draw_click_highlights(frame, monitor)

        if self.webcam_overlay and self._webcam_cap is not None:
            frame = self._draw_webcam_overlay(frame)

        return frame

    def get_capture_size(self) -> tuple[int, int]:
        """Return (width, height) of the capture area."""
        if self.region is not None:
            return self.region.width, self.region.height
        with mss.mss() as sct:
            mon = sct.monitors[self.monitor_index]
            return mon["width"], mon["height"]

    # ------------------------------------------------------------------
    # Mouse-click highlights
    # ------------------------------------------------------------------

    def _start_mouse_listener(self) -> None:
        """Start a background listener that records click positions."""
        def on_click(x: int, y: int, button: mouse.Button, pressed: bool) -> None:
            if pressed:
                self._click_positions.append((x, y, time.time()))

        self._mouse_listener = mouse.Listener(on_click=on_click)
        self._mouse_listener.daemon = True
        self._mouse_listener.start()

    def _draw_click_highlights(
        self, frame: np.ndarray, monitor: dict
    ) -> np.ndarray:
        """Draw fading circles at recent click positions."""
        now = time.time()
        highlight_duration = 0.6  # seconds

        # Remove expired highlights
        self._click_positions = [
            (x, y, t) for x, y, t in self._click_positions
            if now - t < highlight_duration
        ]

        offset_x = monitor.get("left", 0)
        offset_y = monitor.get("top", 0)

        for x, y, t in self._click_positions:
            elapsed = now - t
            alpha = max(0.0, 1.0 - elapsed / highlight_duration)
            radius = int(20 + 10 * (1.0 - alpha))
            colour = (0, int(200 * alpha), int(255 * alpha))  # orange → fade
            thickness = max(1, int(3 * alpha))

            # Translate absolute screen coords to frame-relative coords
            fx = x - offset_x
            fy = y - offset_y

            if 0 <= fx < frame.shape[1] and 0 <= fy < frame.shape[0]:
                cv2.circle(frame, (fx, fy), radius, colour, thickness, cv2.LINE_AA)

        return frame

    # ------------------------------------------------------------------
    # Webcam overlay
    # ------------------------------------------------------------------

    def _draw_webcam_overlay(self, frame: np.ndarray) -> np.ndarray:
        """Overlay a small webcam feed in the bottom-right corner."""
        if self._webcam_cap is None:
            return frame

        ret, cam_frame = self._webcam_cap.read()
        if not ret:
            return frame

        # Resize webcam to a small thumbnail
        fh, fw = frame.shape[:2]
        cam_h = fh // 5
        cam_w = int(cam_frame.shape[1] * (cam_h / cam_frame.shape[0]))
        cam_frame = cv2.resize(cam_frame, (cam_w, cam_h))

        # Position: bottom-right with 10px margin
        y_off = fh - cam_h - 10
        x_off = fw - cam_w - 10

        if y_off >= 0 and x_off >= 0:
            # Add a border
            cv2.rectangle(
                frame,
                (x_off - 2, y_off - 2),
                (x_off + cam_w + 2, y_off + cam_h + 2),
                (255, 255, 255),
                2,
            )
            frame[y_off : y_off + cam_h, x_off : x_off + cam_w] = cam_frame

        return frame
