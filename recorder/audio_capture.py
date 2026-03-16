"""
Audio capture module using ``sounddevice`` for cross-platform microphone
recording.

Records raw PCM samples into a thread-safe buffer that can be consumed
by the video encoder for muxing into the final MP4.
"""

from __future__ import annotations

import threading
import wave
from io import BytesIO
from typing import Optional

import numpy as np
import sounddevice as sd


class AudioCapture:
    """
    Microphone audio capture using ``sounddevice``.

    Parameters
    ----------
    sample_rate : int
        Audio sample rate in Hz (default 44100).
    channels : int
        Number of audio channels (default 2 for stereo).
    """

    def __init__(
        self,
        sample_rate: int = 44100,
        channels: int = 2,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels

        self._stream: Optional[sd.InputStream] = None
        self._buffer: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._is_paused = False
        self._is_recording = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start capturing audio from the default microphone."""
        self._buffer.clear()
        self._is_paused = False
        self._is_recording = True

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="int16",
            callback=self._audio_callback,
        )
        self._stream.start()

    def pause(self) -> None:
        """Pause audio capture (incoming samples are silently dropped)."""
        self._is_paused = True

    def resume(self) -> None:
        """Resume audio capture after a pause."""
        self._is_paused = False

    def stop(self) -> None:
        """Stop audio capture and close the stream."""
        self._is_recording = False
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    # ------------------------------------------------------------------
    # Data access
    # ------------------------------------------------------------------

    def get_audio_data(self) -> np.ndarray:
        """Return all recorded audio as a single int16 numpy array."""
        with self._lock:
            if not self._buffer:
                return np.array([], dtype=np.int16)
            return np.concatenate(self._buffer, axis=0)

    def save_to_wav(self, filepath: str) -> None:
        """
        Write the recorded audio buffer to a WAV file.

        This is used as an intermediate step so FFmpeg can mux the
        audio track into the final MP4.
        """
        data = self.get_audio_data()
        if data.size == 0:
            return

        with wave.open(filepath, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)  # int16 = 2 bytes
            wf.setframerate(self.sample_rate)
            wf.writeframes(data.tobytes())

    def get_wav_bytes(self) -> bytes:
        """Return the recorded audio as in-memory WAV bytes."""
        data = self.get_audio_data()
        if data.size == 0:
            return b""

        buf = BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(data.tobytes())

        return buf.getvalue()

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    @property
    def has_data(self) -> bool:
        with self._lock:
            return len(self._buffer) > 0

    # ------------------------------------------------------------------
    # Internal callback
    # ------------------------------------------------------------------

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice for each audio block."""
        if self._is_paused or not self._is_recording:
            return
        with self._lock:
            self._buffer.append(indata.copy())

    # ------------------------------------------------------------------
    # Device helpers
    # ------------------------------------------------------------------

    @staticmethod
    def list_devices() -> list[dict]:
        """Return a list of available audio input devices."""
        devices = sd.query_devices()
        result = []
        for i, dev in enumerate(devices):
            if dev["max_input_channels"] > 0:
                result.append({"index": i, "name": dev["name"], "channels": dev["max_input_channels"]})
        return result
