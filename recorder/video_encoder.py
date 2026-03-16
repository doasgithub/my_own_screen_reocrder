"""
Video encoder module wrapping FFmpeg as a subprocess.

Accepts raw BGR frames via stdin pipe and produces an H.264-encoded
MP4 file.  Audio is muxed in a separate finalization step using a
temporary WAV file.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import Optional

import numpy as np


def _find_ffmpeg() -> str:
    """Locate the ffmpeg binary on the system PATH or via imageio-ffmpeg."""
    # Try system PATH first
    path = shutil.which("ffmpeg")
    if path is not None:
        return path

    # Fallback: use the static binary bundled with imageio-ffmpeg (pip)
    try:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
        if path and os.path.isfile(path):
            return path
    except ImportError:
        pass

    raise FileNotFoundError(
        "FFmpeg not found. Install it via:\n"
        "  pip install imageio-ffmpeg\n"
        "  OR https://ffmpeg.org/download.html"
    )


class VideoEncoder:
    """
    Encode raw BGR frames to MP4 (H.264) via FFmpeg subprocess.

    The encoder operates in two phases:

    1. **Recording** – raw video frames are piped to FFmpeg's stdin and
       written to a temporary video-only MP4.
    2. **Finalizing** – if audio was recorded, FFmpeg muxes the temporary
       video file with a WAV audio file into the final output MP4.

    Parameters
    ----------
    output_path : str
        Final MP4 output file path.
    width : int
        Frame width in pixels.
    height : int
        Frame height in pixels.
    fps : int
        Frames per second.
    """

    def __init__(
        self,
        output_path: str,
        width: int,
        height: int,
        fps: int = 30,
    ) -> None:
        self.output_path = output_path
        self.width = width
        self.height = height
        self.fps = fps

        self._ffmpeg_bin = _find_ffmpeg()
        self._process: Optional[subprocess.Popen] = None
        self._temp_video_path: Optional[str] = None
        self._frame_count = 0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the FFmpeg encoder subprocess."""
        # We always write video to a temp file first, so we can optionally
        # mux audio in the finalize step.
        fd, self._temp_video_path = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)

        cmd = [
            self._ffmpeg_bin,
            "-y",                              # overwrite output
            "-f", "rawvideo",                   # input format
            "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24",               # OpenCV BGR
            "-s", f"{self.width}x{self.height}",
            "-r", str(self.fps),
            "-i", "-",                          # stdin pipe
            "-c:v", "libx264",                  # H.264 codec
            "-preset", "ultrafast",             # low latency
            "-pix_fmt", "yuv420p",              # compatibility
            "-movflags", "+faststart",          # web-friendly
            self._temp_video_path,
        ]

        # Use CREATE_NO_WINDOW on Windows to suppress console popup
        kwargs: dict = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        self._process = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **kwargs,
        )
        self._frame_count = 0

    def write_frame(self, frame: np.ndarray) -> None:
        """
        Write a single BGR frame to the encoder.

        Parameters
        ----------
        frame : np.ndarray
            Frame array of shape ``(height, width, 3)`` with dtype uint8.
        """
        if self._process is None or self._process.stdin is None:
            raise RuntimeError("Encoder not started — call start() first")

        # Ensure correct dimensions
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            import cv2
            frame = cv2.resize(frame, (self.width, self.height))

        try:
            self._process.stdin.write(frame.tobytes())
            self._frame_count += 1
        except BrokenPipeError:
            pass  # encoder may have been killed

    def stop(self) -> None:
        """Close the stdin pipe and wait for FFmpeg to finish."""
        if self._process is not None:
            if self._process.stdin is not None:
                try:
                    self._process.stdin.close()
                except Exception:
                    pass
            self._process.wait(timeout=30)
            self._process = None

    def finalize(self, audio_wav_path: Optional[str] = None) -> None:
        """
        Finalize the recording.

        If *audio_wav_path* is provided, mux video + audio into the final
        MP4.  Otherwise, just move the temp video to the output path.
        """
        if self._temp_video_path is None:
            return

        if audio_wav_path and os.path.isfile(audio_wav_path):
            # Mux video + audio
            cmd = [
                self._ffmpeg_bin,
                "-y",
                "-i", self._temp_video_path,
                "-i", audio_wav_path,
                "-c:v", "copy",            # no re-encoding
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                self.output_path,
            ]

            kwargs: dict = {}
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
                **kwargs,
            )

            # Clean up temp files
            self._safe_remove(self._temp_video_path)
            self._safe_remove(audio_wav_path)
        else:
            # No audio – just rename temp file
            if os.path.exists(self.output_path):
                os.remove(self.output_path)
            shutil.move(self._temp_video_path, self.output_path)

        self._temp_video_path = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def frame_count(self) -> int:
        """Number of frames written so far."""
        return self._frame_count

    @property
    def is_running(self) -> bool:
        """True if the encoder subprocess is alive."""
        return self._process is not None and self._process.poll() is None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_remove(path: str) -> None:
        """Remove a file, ignoring errors if it doesn't exist."""
        try:
            os.remove(path)
        except OSError:
            pass
