"""
Unit tests for the audio capture module.
"""

import time

import numpy as np
import pytest

from recorder.audio_capture import AudioCapture


class TestAudioCapture:
    """Tests for AudioCapture functionality."""

    def test_list_devices(self) -> None:
        """list_devices should return a list (may be empty if no mic)."""
        devices = AudioCapture.list_devices()
        assert isinstance(devices, list)

    def test_start_stop_no_error(self) -> None:
        """Starting and stopping capture should not raise exceptions."""
        try:
            cap = AudioCapture()
            cap.start()
            time.sleep(0.3)
            cap.stop()
        except Exception as exc:
            # May fail in CI with no audio device — skip gracefully
            pytest.skip(f"No audio device available: {exc}")

    def test_get_audio_data_empty_before_start(self) -> None:
        """get_audio_data should return an empty array before recording."""
        cap = AudioCapture()
        data = cap.get_audio_data()
        assert isinstance(data, np.ndarray)
        assert data.size == 0

    def test_buffer_has_data_after_recording(self) -> None:
        """After recording briefly, the buffer should contain samples."""
        try:
            cap = AudioCapture(sample_rate=44100, channels=1)
            cap.start()
            time.sleep(0.5)
            cap.stop()
        except Exception as exc:
            pytest.skip(f"No audio device available: {exc}")

        data = cap.get_audio_data()
        assert data.size > 0

    def test_pause_prevents_buffering(self) -> None:
        """While paused, no new samples should be added."""
        try:
            cap = AudioCapture(sample_rate=44100, channels=1)
            cap.start()
            time.sleep(0.2)
            cap.pause()
            paused_size = cap.get_audio_data().size
            time.sleep(0.3)
            still_paused_size = cap.get_audio_data().size
            cap.stop()
        except Exception as exc:
            pytest.skip(f"No audio device available: {exc}")

        # Size should not have grown while paused
        assert still_paused_size == paused_size

    def test_save_to_wav(self, tmp_path) -> None:
        """save_to_wav should create a valid WAV file."""
        try:
            cap = AudioCapture(sample_rate=44100, channels=1)
            cap.start()
            time.sleep(0.3)
            cap.stop()
        except Exception as exc:
            pytest.skip(f"No audio device available: {exc}")

        wav_path = str(tmp_path / "test.wav")
        cap.save_to_wav(wav_path)

        import os
        assert os.path.isfile(wav_path)
        assert os.path.getsize(wav_path) > 0
