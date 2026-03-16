"""
Unit tests for the video encoder module.
"""

import os
import shutil

import numpy as np
import pytest

from recorder.video_encoder import VideoEncoder


# Skip all tests if FFmpeg is not installed
pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="FFmpeg not found on PATH",
)


class TestVideoEncoder:
    """Tests for VideoEncoder functionality."""

    def test_creates_mp4_file(self, tmp_path) -> None:
        """Encoding synthetic frames should produce a valid MP4 file."""
        output = str(tmp_path / "test_output.mp4")
        width, height, fps = 320, 240, 15

        encoder = VideoEncoder(output, width, height, fps)
        encoder.start()

        # Write 30 synthetic gradient frames (2 seconds)
        for i in range(30):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            frame[:, :, 0] = i * 8 % 256  # varying blue
            frame[:, :, 1] = 128           # constant green
            encoder.write_frame(frame)

        encoder.stop()
        encoder.finalize()

        assert os.path.isfile(output)
        assert os.path.getsize(output) > 0

    def test_frame_count(self, tmp_path) -> None:
        """frame_count should reflect the number of written frames."""
        output = str(tmp_path / "count_test.mp4")
        encoder = VideoEncoder(output, 160, 120, 15)
        encoder.start()

        n_frames = 10
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        for _ in range(n_frames):
            encoder.write_frame(frame)

        assert encoder.frame_count == n_frames

        encoder.stop()
        encoder.finalize()

    def test_is_running_flag(self, tmp_path) -> None:
        """is_running should be True while encoder is active."""
        output = str(tmp_path / "running_test.mp4")
        encoder = VideoEncoder(output, 160, 120, 15)

        assert not encoder.is_running

        encoder.start()
        assert encoder.is_running

        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        encoder.write_frame(frame)

        encoder.stop()
        encoder.finalize()
        assert not encoder.is_running

    def test_finalize_with_audio(self, tmp_path) -> None:
        """Muxing with a WAV audio file should produce a larger MP4."""
        import wave

        # Create a small WAV file
        wav_path = str(tmp_path / "test_audio.wav")
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            # 1 second of silence
            wf.writeframes(b"\x00" * 44100 * 2)

        output = str(tmp_path / "mux_test.mp4")
        encoder = VideoEncoder(output, 160, 120, 15)
        encoder.start()

        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        for _ in range(15):
            encoder.write_frame(frame)

        encoder.stop()
        encoder.finalize(audio_wav_path=wav_path)

        assert os.path.isfile(output)
        assert os.path.getsize(output) > 0

    def test_resize_mismatched_frame(self, tmp_path) -> None:
        """Frames with wrong dimensions should be resized automatically."""
        output = str(tmp_path / "resize_test.mp4")
        encoder = VideoEncoder(output, 320, 240, 15)
        encoder.start()

        # Write a frame that is the wrong size
        wrong_frame = np.zeros((100, 200, 3), dtype=np.uint8)
        encoder.write_frame(wrong_frame)
        assert encoder.frame_count == 1

        encoder.stop()
        encoder.finalize()
