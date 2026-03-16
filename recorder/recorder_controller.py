"""
Recorder controller — orchestrates screen capture, audio capture, and
video encoding across multiple threads.

Emits PyQt6 signals so the GUI can react to state and timer changes
without polling.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from datetime import datetime
from enum import Enum, auto
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal

from recorder.audio_capture import AudioCapture
from recorder.screen_capture import CaptureRegion, ScreenCapture
from recorder.video_encoder import VideoEncoder


class RecorderState(Enum):
    """Possible states of the recorder."""
    IDLE = auto()
    RECORDING = auto()
    PAUSED = auto()


class RecorderController(QObject):
    """
    Central controller that ties together screen capture, audio capture,
    and video encoding.

    Signals
    -------
    state_changed(str)
        Emitted when the recording state changes.
    timer_updated(str)
        Emitted every second with the elapsed time string ``"MM:SS"``.
    recording_finished(str)
        Emitted with the output file path when recording completes.
    error_occurred(str)
        Emitted when an error is encountered.
    """

    state_changed = pyqtSignal(str)
    timer_updated = pyqtSignal(str)
    recording_finished = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)

        self._state = RecorderState.IDLE
        self._screen_capture: Optional[ScreenCapture] = None
        self._audio_capture: Optional[AudioCapture] = None
        self._encoder: Optional[VideoEncoder] = None

        # Recording settings (set before start)
        self.fps: int = 30
        self.monitor_index: int = 1
        self.region: Optional[CaptureRegion] = None
        self.record_audio: bool = True
        self.output_dir: str = os.path.expanduser("~/Videos")
        self.mouse_highlight: bool = False
        self.webcam_overlay: bool = False
        self.keypress_overlay: bool = False

        # Threading
        self._capture_thread: Optional[threading.Thread] = None
        self._timer_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        # Timer tracking
        self._start_time: float = 0.0
        self._elapsed: float = 0.0
        self._pause_start: float = 0.0
        self._total_paused: float = 0.0

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def state(self) -> RecorderState:
        return self._state

    @property
    def is_recording(self) -> bool:
        return self._state in (RecorderState.RECORDING, RecorderState.PAUSED)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start_recording(self) -> None:
        """Begin a new recording session."""
        if self._state != RecorderState.IDLE:
            return

        try:
            self._setup_recording()
        except Exception as exc:
            self.error_occurred.emit(str(exc))
            return

        self._stop_event.clear()
        self._pause_event.clear()
        self._total_paused = 0.0
        self._start_time = time.time()

        self._state = RecorderState.RECORDING
        self.state_changed.emit("recording")

        # Start capture loop in a background thread
        self._capture_thread = threading.Thread(
            target=self._capture_loop, daemon=True
        )
        self._capture_thread.start()

        # Start timer update thread
        self._timer_thread = threading.Thread(
            target=self._timer_loop, daemon=True
        )
        self._timer_thread.start()

    def pause_recording(self) -> None:
        """Pause the current recording."""
        if self._state != RecorderState.RECORDING:
            return

        self._pause_event.set()
        self._pause_start = time.time()
        self._state = RecorderState.PAUSED
        self.state_changed.emit("paused")

        if self._audio_capture:
            self._audio_capture.pause()

    def resume_recording(self) -> None:
        """Resume a paused recording."""
        if self._state != RecorderState.PAUSED:
            return

        self._total_paused += time.time() - self._pause_start
        self._pause_event.clear()
        self._state = RecorderState.RECORDING
        self.state_changed.emit("recording")

        if self._audio_capture:
            self._audio_capture.resume()

    def stop_recording(self) -> None:
        """Stop recording and finalize the output file."""
        if self._state == RecorderState.IDLE:
            return

        # If paused, account for final pause time
        if self._state == RecorderState.PAUSED:
            self._total_paused += time.time() - self._pause_start

        self._stop_event.set()
        self._pause_event.clear()  # unblock capture loop if paused
        self._state = RecorderState.IDLE
        self.state_changed.emit("idle")

        # Wait for threads to finish
        if self._capture_thread is not None:
            self._capture_thread.join(timeout=10)
            self._capture_thread = None
        if self._timer_thread is not None:
            self._timer_thread.join(timeout=5)
            self._timer_thread = None

        # Finalize in a separate thread to avoid blocking the GUI
        threading.Thread(target=self._finalize, daemon=True).start()

    def toggle_recording(self) -> None:
        """Toggle between idle ↔ recording (for hotkey use)."""
        if self._state == RecorderState.IDLE:
            self.start_recording()
        else:
            self.stop_recording()

    def toggle_pause(self) -> None:
        """Toggle between recording ↔ paused (for hotkey use)."""
        if self._state == RecorderState.RECORDING:
            self.pause_recording()
        elif self._state == RecorderState.PAUSED:
            self.resume_recording()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _generate_filename(self) -> str:
        """Generate a timestamped output filename."""
        os.makedirs(self.output_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.output_dir, f"recording_{ts}.mp4")

    def _setup_recording(self) -> None:
        """Initialize all sub-components before starting."""
        # Screen capture
        self._screen_capture = ScreenCapture(
            fps=self.fps,
            monitor_index=self.monitor_index,
            region=self.region,
            mouse_highlight=self.mouse_highlight,
            webcam_overlay=self.webcam_overlay,
        )
        self._screen_capture.start()
        width, height = self._screen_capture.get_capture_size()

        # Video encoder
        self._output_path = self._generate_filename()
        self._encoder = VideoEncoder(
            output_path=self._output_path,
            width=width,
            height=height,
            fps=self.fps,
        )
        self._encoder.start()

        # Audio capture
        if self.record_audio:
            self._audio_capture = AudioCapture()
            self._audio_capture.start()
        else:
            self._audio_capture = None

    def _capture_loop(self) -> None:
        """
        Main frame-grabbing loop running in a background thread.

        Grabs frames at the configured FPS and pipes them to the encoder.
        """
        if self._screen_capture is None or self._encoder is None:
            return

        interval = self._screen_capture.frame_interval

        while not self._stop_event.is_set():
            # If paused, wait until resumed or stopped
            if self._pause_event.is_set():
                time.sleep(0.05)
                continue

            loop_start = time.perf_counter()

            try:
                frame = self._screen_capture.grab_frame()

                # Optional: draw key overlay directly on the frame
                # (handled in screen_capture if enabled)

                self._encoder.write_frame(frame)
            except Exception:
                pass  # skip dropped frame

            # Maintain target FPS by sleeping the remainder of the interval
            elapsed = time.perf_counter() - loop_start
            sleep_time = interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _timer_loop(self) -> None:
        """Emit elapsed-time updates every second."""
        while not self._stop_event.is_set():
            if not self._pause_event.is_set():
                elapsed = time.time() - self._start_time - self._total_paused
                mins, secs = divmod(int(elapsed), 60)
                self.timer_updated.emit(f"{mins:02d}:{secs:02d}")
            time.sleep(1.0)

    def _finalize(self) -> None:
        """Stop all sub-components and produce the final MP4."""
        try:
            # Stop encoder (closes stdin pipe, waits for FFmpeg)
            if self._encoder:
                self._encoder.stop()

            # Stop audio
            audio_wav_path: Optional[str] = None
            if self._audio_capture and self._audio_capture.has_data:
                fd, audio_wav_path = tempfile.mkstemp(suffix=".wav")
                os.close(fd)
                self._audio_capture.save_to_wav(audio_wav_path)
            if self._audio_capture:
                self._audio_capture.stop()

            # Mux audio into final file
            if self._encoder:
                self._encoder.finalize(audio_wav_path)

            # Stop screen capture (releases mss + webcam)
            if self._screen_capture:
                self._screen_capture.stop()

            self.recording_finished.emit(self._output_path)

        except Exception as exc:
            self.error_occurred.emit(f"Finalization error: {exc}")
