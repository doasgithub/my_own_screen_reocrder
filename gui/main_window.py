"""
Main window — modern dark-themed PyQt6 GUI for the screen recorder.

Provides buttons for Start / Pause / Stop, FPS selector, monitor / region
picker, microphone toggle, output folder selector, recording timer, and
toggles for advanced overlays (webcam, mouse clicks, key presses).
"""

from __future__ import annotations

import os
import sys
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QCheckBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from recorder.recorder_controller import RecorderController, RecorderState
from recorder.screen_capture import ScreenCapture
from utils.hotkeys import HotkeyManager, KeyPressOverlay
from utils.region_selector import RegionSelector


# ── Stylesheet ──────────────────────────────────────────────────────────

DARK_STYLESHEET = """
/* ── Global ─────────────────────────────────────────── */
QMainWindow, QWidget {
    background-color: #1a1b26;
    color: #c0caf5;
    font-family: "Segoe UI", "Roboto", "Helvetica Neue", sans-serif;
    font-size: 13px;
}

/* ── Group boxes ────────────────────────────────────── */
QGroupBox {
    border: 1px solid #3b3d57;
    border-radius: 8px;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    font-weight: 600;
    color: #7aa2f7;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

/* ── Buttons ────────────────────────────────────────── */
QPushButton {
    background-color: #3b3d57;
    color: #c0caf5;
    border: none;
    border-radius: 6px;
    padding: 8px 18px;
    font-weight: 600;
    min-height: 28px;
}
QPushButton:hover {
    background-color: #545782;
}
QPushButton:pressed {
    background-color: #7aa2f7;
    color: #1a1b26;
}
QPushButton:disabled {
    background-color: #24253a;
    color: #565a7e;
}
QPushButton#startBtn {
    background-color: #9ece6a;
    color: #1a1b26;
}
QPushButton#startBtn:hover {
    background-color: #b5e890;
}
QPushButton#pauseBtn {
    background-color: #e0af68;
    color: #1a1b26;
}
QPushButton#pauseBtn:hover {
    background-color: #ebc88d;
}
QPushButton#stopBtn {
    background-color: #f7768e;
    color: #1a1b26;
}
QPushButton#stopBtn:hover {
    background-color: #ff99aa;
}

/* ── Combo / Line Edits ─────────────────────────────── */
QComboBox, QLineEdit {
    background-color: #24253a;
    color: #c0caf5;
    border: 1px solid #3b3d57;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 26px;
}
QComboBox:hover, QLineEdit:hover {
    border-color: #7aa2f7;
}
QComboBox::drop-down {
    border: none;
    padding-right: 6px;
}
QComboBox QAbstractItemView {
    background-color: #24253a;
    color: #c0caf5;
    border: 1px solid #3b3d57;
    selection-background-color: #3b3d57;
}

/* ── Checkboxes ─────────────────────────────────────── */
QCheckBox {
    spacing: 6px;
    color: #c0caf5;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3b3d57;
    background-color: #24253a;
}
QCheckBox::indicator:checked {
    background-color: #7aa2f7;
    border-color: #7aa2f7;
}

/* ── Labels ─────────────────────────────────────────── */
QLabel#timerLabel {
    font-size: 32px;
    font-weight: 700;
    color: #c0caf5;
    letter-spacing: 4px;
}

/* ── Status bar ─────────────────────────────────────── */
QStatusBar {
    background-color: #16161e;
    color: #565a7e;
    font-size: 11px;
    border-top: 1px solid #3b3d57;
}
"""


class MainWindow(QMainWindow):
    """Primary application window for the screen recorder."""

    def __init__(self) -> None:
        super().__init__()

        self.setWindowTitle("Screen Recorder")
        self.setMinimumSize(480, 620)
        self.resize(500, 660)

        # ── Controller ──────────────────────────────────────────────
        self._controller = RecorderController()
        self._controller.state_changed.connect(self._on_state_changed)
        self._controller.timer_updated.connect(self._on_timer_updated)
        self._controller.recording_finished.connect(self._on_recording_finished)
        self._controller.error_occurred.connect(self._on_error)

        # ── Hotkeys ─────────────────────────────────────────────────
        self._hotkey_manager = HotkeyManager(
            on_toggle_record=self._controller.toggle_recording,
            on_toggle_pause=self._controller.toggle_pause,
        )
        self._hotkey_manager.start()

        # ── Key press overlay tracker ───────────────────────────────
        self._key_overlay = KeyPressOverlay()

        # ── Build UI ────────────────────────────────────────────────
        self._build_ui()
        self._update_button_states("idle")

        self.setStyleSheet(DARK_STYLESHEET)

    # ==================================================================
    # UI construction
    # ==================================================================

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(12)
        root.setContentsMargins(16, 16, 16, 16)

        # ── Timer ───────────────────────────────────────────────────
        self._timer_label = QLabel("00:00")
        self._timer_label.setObjectName("timerLabel")
        self._timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._timer_label)

        # ── Control buttons ─────────────────────────────────────────
        btn_box = QHBoxLayout()
        self._start_btn = QPushButton("⏺  Start")
        self._start_btn.setObjectName("startBtn")
        self._start_btn.clicked.connect(self._on_start)

        self._pause_btn = QPushButton("⏸  Pause")
        self._pause_btn.setObjectName("pauseBtn")
        self._pause_btn.clicked.connect(self._on_pause)

        self._stop_btn = QPushButton("⏹  Stop")
        self._stop_btn.setObjectName("stopBtn")
        self._stop_btn.clicked.connect(self._on_stop)

        for btn in (self._start_btn, self._pause_btn, self._stop_btn):
            btn_box.addWidget(btn)
        root.addLayout(btn_box)

        # ── Recording settings ──────────────────────────────────────
        settings_group = QGroupBox("Recording Settings")
        sg = QVBoxLayout(settings_group)

        # FPS
        fps_row = QHBoxLayout()
        fps_row.addWidget(QLabel("FPS:"))
        self._fps_combo = QComboBox()
        self._fps_combo.addItems(["15", "30", "60"])
        self._fps_combo.setCurrentText("30")
        fps_row.addWidget(self._fps_combo)
        sg.addLayout(fps_row)

        # Monitor / Region
        source_row = QHBoxLayout()
        source_row.addWidget(QLabel("Source:"))
        self._source_combo = QComboBox()
        self._populate_monitors()
        source_row.addWidget(self._source_combo)

        self._region_btn = QPushButton("Select Region")
        self._region_btn.clicked.connect(self._on_select_region)
        source_row.addWidget(self._region_btn)
        sg.addLayout(source_row)

        root.addWidget(settings_group)

        # ── Audio ───────────────────────────────────────────────────
        audio_group = QGroupBox("Audio")
        ag = QVBoxLayout(audio_group)
        self._mic_check = QCheckBox("Record microphone audio")
        self._mic_check.setChecked(True)
        ag.addWidget(self._mic_check)
        root.addWidget(audio_group)

        # ── Advanced overlays ───────────────────────────────────────
        adv_group = QGroupBox("Advanced Overlays")
        avl = QVBoxLayout(adv_group)
        self._webcam_check = QCheckBox("Webcam overlay")
        self._mouse_check = QCheckBox("Mouse click highlight")
        self._keys_check = QCheckBox("Key press overlay")
        for cb in (self._webcam_check, self._mouse_check, self._keys_check):
            avl.addWidget(cb)
        root.addWidget(adv_group)

        # ── Output folder ──────────────────────────────────────────
        out_group = QGroupBox("Output")
        og = QHBoxLayout(out_group)
        self._output_edit = QLineEdit(os.path.expanduser("~/Videos"))
        self._output_edit.setReadOnly(True)
        og.addWidget(self._output_edit)
        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._on_browse_output)
        og.addWidget(browse_btn)
        root.addWidget(out_group)

        # ── Hotkey hint ─────────────────────────────────────────────
        hint = QLabel(
            "Hotkeys:  Ctrl+Shift+R  Start / Stop  ·  Ctrl+Shift+P  Pause"
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #565a7e; font-size: 11px;")
        root.addWidget(hint)

        root.addStretch()

        # ── Status bar ──────────────────────────────────────────────
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("Ready")

    # ==================================================================
    # Button handlers
    # ==================================================================

    def _on_start(self) -> None:
        self._apply_settings()
        self._controller.start_recording()

    def _on_pause(self) -> None:
        if self._controller.state == RecorderState.PAUSED:
            self._controller.resume_recording()
        else:
            self._controller.pause_recording()

    def _on_stop(self) -> None:
        self._controller.stop_recording()

    def _on_select_region(self) -> None:
        """Open the region selector overlay."""
        # Minimize this window so it doesn't get captured in the selector
        self.showMinimized()
        QApplication.processEvents()

        region = RegionSelector.select_region()

        self.showNormal()
        self.activateWindow()

        if region:
            self._controller.region = region
            self._source_combo.setCurrentText(
                f"Region ({region.width}×{region.height})"
            )

    def _on_browse_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Select Output Folder", self._output_edit.text()
        )
        if folder:
            self._output_edit.setText(folder)

    # ==================================================================
    # Controller signal slots
    # ==================================================================

    def _on_state_changed(self, state_str: str) -> None:
        self._update_button_states(state_str)
        messages = {
            "recording": "Recording…",
            "paused": "Paused",
            "idle": "Ready",
        }
        self._status_bar.showMessage(messages.get(state_str, state_str))

    def _on_timer_updated(self, text: str) -> None:
        self._timer_label.setText(text)

    def _on_recording_finished(self, path: str) -> None:
        self._timer_label.setText("00:00")
        self._status_bar.showMessage(f"Saved: {path}", 8000)

    def _on_error(self, msg: str) -> None:
        self._status_bar.showMessage(f"Error: {msg}", 8000)

    # ==================================================================
    # Helpers
    # ==================================================================

    def _apply_settings(self) -> None:
        """Push the current UI settings into the controller."""
        self._controller.fps = int(self._fps_combo.currentText())
        self._controller.record_audio = self._mic_check.isChecked()
        self._controller.output_dir = self._output_edit.text()
        self._controller.webcam_overlay = self._webcam_check.isChecked()
        self._controller.mouse_highlight = self._mouse_check.isChecked()
        self._controller.keypress_overlay = self._keys_check.isChecked()

        # Monitor selection
        idx = self._source_combo.currentIndex()
        source_text = self._source_combo.currentText()
        if source_text.startswith("Region"):
            pass  # region already set via _on_select_region
        else:
            self._controller.region = None
            # index 0 in combo = "All monitors" = monitor 0 in mss
            # index 1 = Monitor 1 = monitor 1, etc.
            self._controller.monitor_index = idx

    def _update_button_states(self, state: str) -> None:
        is_idle = state == "idle"
        is_recording = state == "recording"
        is_paused = state == "paused"

        self._start_btn.setEnabled(is_idle)
        self._pause_btn.setEnabled(is_recording or is_paused)
        self._stop_btn.setEnabled(is_recording or is_paused)

        if is_paused:
            self._pause_btn.setText("▶  Resume")
        else:
            self._pause_btn.setText("⏸  Pause")

        # Disable settings while recording
        for w in (
            self._fps_combo,
            self._source_combo,
            self._region_btn,
            self._mic_check,
            self._webcam_check,
            self._mouse_check,
            self._keys_check,
        ):
            w.setEnabled(is_idle)

    def _populate_monitors(self) -> None:
        """Fill the source combo with available monitors."""
        try:
            monitors = ScreenCapture.list_monitors()
        except Exception:
            monitors = []

        self._source_combo.clear()
        if len(monitors) > 0:
            self._source_combo.addItem("All Monitors")
        for i, mon in enumerate(monitors[1:], start=1):
            w, h = mon.get("width", "?"), mon.get("height", "?")
            self._source_combo.addItem(f"Monitor {i}  ({w}×{h})")

        if self._source_combo.count() >= 2:
            self._source_combo.setCurrentIndex(1)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Ensure resources are cleaned up on window close."""
        if self._controller.is_recording:
            self._controller.stop_recording()
        self._hotkey_manager.stop()
        super().closeEvent(event)
