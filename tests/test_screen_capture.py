"""
Unit tests for the screen capture module.
"""

import numpy as np
import pytest

from recorder.screen_capture import CaptureRegion, ScreenCapture


class TestScreenCapture:
    """Tests for ScreenCapture functionality."""

    def test_list_monitors_returns_list(self) -> None:
        """list_monitors should return a non-empty list of dicts."""
        monitors = ScreenCapture.list_monitors()
        assert isinstance(monitors, list)
        assert len(monitors) >= 1  # at least the "all monitors" entry

    def test_list_monitors_format(self) -> None:
        """Each monitor dict should contain left, top, width, height."""
        monitors = ScreenCapture.list_monitors()
        for mon in monitors:
            assert "left" in mon
            assert "top" in mon
            assert "width" in mon
            assert "height" in mon

    def test_grab_frame_returns_ndarray(self) -> None:
        """grab_frame should return a 3-channel BGR numpy array."""
        cap = ScreenCapture(fps=15, monitor_index=1)
        cap.start()
        try:
            frame = cap.grab_frame()
            assert isinstance(frame, np.ndarray)
            assert frame.ndim == 3
            assert frame.shape[2] == 3  # BGR
        finally:
            cap.stop()

    def test_grab_frame_dimensions_match_monitor(self) -> None:
        """Frame dimensions should match the specified monitor."""
        cap = ScreenCapture(fps=15, monitor_index=1)
        cap.start()
        try:
            width, height = cap.get_capture_size()
            frame = cap.grab_frame()
            assert frame.shape[0] == height
            assert frame.shape[1] == width
        finally:
            cap.stop()

    def test_region_capture(self) -> None:
        """Capturing a custom region should return matching dimensions."""
        region = CaptureRegion(x=100, y=100, width=320, height=240)
        cap = ScreenCapture(fps=15, region=region)
        cap.start()
        try:
            frame = cap.grab_frame()
            assert frame.shape[0] == 240
            assert frame.shape[1] == 320
        finally:
            cap.stop()

    def test_capture_region_to_mss_monitor(self) -> None:
        """CaptureRegion.to_mss_monitor should produce the correct dict."""
        region = CaptureRegion(x=50, y=60, width=800, height=600)
        mon = region.to_mss_monitor()
        assert mon == {"left": 50, "top": 60, "width": 800, "height": 600}

    def test_frame_interval(self) -> None:
        """frame_interval should equal 1/fps."""
        for fps in (15, 30, 60):
            cap = ScreenCapture(fps=fps)
            assert abs(cap.frame_interval - 1.0 / fps) < 1e-9

    def test_start_stop_idempotent(self) -> None:
        """Calling stop without start should not raise."""
        cap = ScreenCapture()
        cap.stop()  # should be safe
