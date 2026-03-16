# 🎬 Screen Recorder

A lightweight, cross-platform desktop screen recorder built entirely with **free and open-source software**. Captures screen video and microphone audio, encoding to MP4 (H.264) via FFmpeg.

---

## ✨ Features

| Category | Feature |
|---|---|
| **Recording** | Full screen, selected region, specific monitor |
| **FPS** | 15 / 30 / 60 — configurable |
| **Audio** | Microphone recording (toggleable) |
| **Output** | MP4 (H.264 video + AAC audio via FFmpeg) |
| **Controls** | Start / Pause / Resume / Stop |
| **Hotkeys** | `Ctrl+Shift+R` Start/Stop · `Ctrl+Shift+P` Pause/Resume |
| **Overlays** | Webcam, mouse-click highlight, key-press display |
| **Multi-monitor** | Capture any connected display |

---

## 🏗️ Architecture

```
screen_recorder/
├── main.py                          # Entry point
├── gui/
│   └── main_window.py               # PyQt6 dark-themed UI
├── recorder/
│   ├── screen_capture.py            # mss-based frame grabbing
│   ├── audio_capture.py             # sounddevice microphone capture
│   ├── video_encoder.py             # FFmpeg subprocess encoder
│   └── recorder_controller.py       # Orchestrator (threads + signals)
├── utils/
│   ├── hotkeys.py                   # Global hotkey listener (pynput)
│   └── region_selector.py           # Translucent region picker
├── tests/
│   ├── test_screen_capture.py
│   ├── test_audio_capture.py
│   └── test_video_encoder.py
└── requirements.txt
```

### Recording Pipeline

```
Screen (mss) ──► Frame Buffer ──► FFmpeg stdin ──► H.264 MP4
Microphone (sounddevice) ──► WAV buffer ──► FFmpeg mux ──► Final MP4
```

---

## 📦 Prerequisites

| Dependency | How to install |
|---|---|
| **Python 3.11+** | [python.org](https://www.python.org/downloads/) |
| **FFmpeg** | Windows: `winget install FFmpeg` · Linux: `sudo apt install ffmpeg` · macOS: `brew install ffmpeg` |

---

## 🚀 Installation

```bash
# Clone or download the project
cd "screen_recorder"

# Create a virtual environment (recommended)
python -m venv venv

# Activate — Windows
venv\Scripts\activate
# Activate — Linux / macOS
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

---

## ▶️ Usage

```bash
python main.py
```

The GUI will open with all controls. You can also control recording via global hotkeys without focusing the window.

### Hotkeys

| Shortcut | Action |
|---|---|
| `Ctrl + Shift + R` | Start / Stop recording |
| `Ctrl + Shift + P` | Pause / Resume recording |

### Steps

1. Select the target monitor or click **Select Region** to pick a custom area.
2. Choose the desired FPS (15, 30, or 60).
3. Toggle the microphone checkbox on/off.
4. (Optional) Enable webcam overlay, mouse highlight, or key overlay.
5. Click **⏺ Start** or press `Ctrl+Shift+R`.
6. Click **⏹ Stop** or press `Ctrl+Shift+R` again to finish.
7. The MP4 file is saved to the output folder (default: `~/Videos`).

---

## 🧪 Testing

```bash
python -m pytest tests/ -v
```

Tests cover screen capture output shapes, audio buffer population, and FFmpeg MP4 generation. Audio tests gracefully skip if no microphone is available. Encoder tests skip if FFmpeg is not installed.

---

## 📦 Building an Executable

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name ScreenRecorder main.py
```

The executable will be in the `dist/` folder.

> **Note:** FFmpeg must still be available on the end-user's PATH. You can bundle it by placing `ffmpeg.exe` alongside the executable and adjusting the `_find_ffmpeg()` function in `video_encoder.py`.

---

## 🔧 Troubleshooting

| Problem | Solution |
|---|---|
| **FFmpeg not found** | Install FFmpeg and ensure it is on your system PATH. |
| **No audio recorded** | Check that a microphone is connected and permitted. Run `python -c "import sounddevice; print(sounddevice.query_devices())"` to list devices. |
| **Black frames** | On Wayland (Linux), `mss` may not work — switch to X11 or XWayland. |
| **Hotkeys not working** | On macOS, grant Accessibility permissions to your terminal / Python. On Linux, ensure `pynput` has input access. |
| **Low FPS / dropped frames** | Lower the FPS setting, close GPU-intensive apps, or capture a smaller region. |
| **PyInstaller build fails** | Ensure all hidden imports are specified. Try: `pyinstaller --onefile --windowed --hidden-import=pynput.keyboard._win32 --hidden-import=pynput.mouse._win32 main.py` |

---

## 📄 License

This project and all its dependencies use permissive open-source licenses (MIT, BSD, Apache 2.0, LGPL). No paid SDKs, cloud APIs, or proprietary codecs are used.

---

## 🛠️ Tech Stack

| Component | Library | License |
|---|---|---|
| Screen capture | [mss](https://github.com/BoboTiG/python-mss) | MIT |
| GUI | [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) | GPL v3 |
| Audio | [sounddevice](https://python-sounddevice.readthedocs.io/) | MIT |
| Arrays | [NumPy](https://numpy.org/) | BSD |
| Image processing | [OpenCV](https://opencv.org/) | Apache 2.0 |
| Hotkeys | [pynput](https://github.com/moses-palmer/pynput) | LGPL v3 |
| Video encoding | [FFmpeg](https://ffmpeg.org/) | LGPL / GPL |
| Testing | [pytest](https://pytest.org/) | MIT |
