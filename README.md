# 🎙️ Local April-Style Voice Assistant

A cross-platform, local, and private voice assistant with a premium glassmorphic desktop overlay UI. Running entirely on your computer using Python, Vosk, and Ollama, this project delivers zero-latency streaming speech, SQLite long-term memory, webcam vision, built-in games, and comprehensive PC control.

---

## 🚀 Quick Start Guide

### Prerequisites

1. **Ollama**: Download and install from [ollama.com](https://ollama.com/).
2. **Pull a Model**: For the best experience on standard hardware (e.g. RTX 4050 with 6GB VRAM), pull a lightweight model:
   ```bash
   ollama pull gemma2:2b
   # or the smart 7B sweet spot:
   ollama pull qwen2.5:7b
   ```
3. **Python**: Ensure Python 3.10+ is installed.

### Launching the Assistant

To launch the assistant, simply double-click or run the batch launcher from the project directory:

```powershell
./run.bat
```

_The launcher automatically configures the Python virtual environment (`.venv`), updates dependencies, starts the Ollama server, downloads the offline Vosk English model, and opens the assistant in Microsoft Edge App Mode._

---

## 🛠️ Project Structure

```
c:\Open April\
├── backend/
│   ├── app.py              # Main FastAPI server & WebSocket connection
│   ├── config.py           # Configuration manager (loads/saves config.json)
│   ├── stt.py              # Speech-to-Text utilizing sounddevice & Vosk
│   ├── tts.py              # Text-to-Speech stream queue manager (pyttsx3)
│   ├── ollama_client.py    # Local LLM connector & Ollama auto-starter
│   ├── actions.py          # PC control execution methods (winget, shell commands)
│   ├── memory.py           # sqlite3 database facts memory manager
│   └── file_reader.py      # PDF, Image base64, and Text file parsing
├── frontend/
│   ├── index.html          # Core markup structure & game modals
│   ├── index.css           # Custom Glassmorphic overlay & breathing state Orb
│   └── main.js             # UI controls, WebSockets, & Snake canvas game
├── run.bat                 # Bootstrapper command file
├── run.py                  # Python virtualenv & dependency manager
└── requirements.txt        # Backend dependencies
```

---

## ✨ Features & Capabilities

### 1. Zero-Latency Streaming Voice

Ollama's streaming tokens are split into sentences in real-time. A background thread-safe worker speaks completed sentences immediately while the model continues generating the rest, reducing voice startup lag to under **1 second**.

### 2. Desktop Overlay UI & Orb Indicator

A futuristic dark glassmorphic panel with high backdrop blurs and a floating glowing Orb indicating assistant states:

- **Indigo Breathing**: Idle, waiting to talk.
- **Teal Aura Pulse**: Listening through the microphone.
- **Rose Spinning**: Thinking / Ollama generating response.
- **Amber Undulating**: Speaking.

### 3. PC Control & Tool Execution

April uses structured tags (e.g. `[ACTION: open_app name="notepad"]`) to execute commands locally:

- **Shell Executions**: Runs any terminal or PowerShell command.
- **File Operations**: Create, edit, read files, and open directories.
- **App Installer**: Installs software via `winget` (Windows) or `brew` (macOS).
- **Device Optimization**: Cleans system temporary files and reports RAM/CPU load.

### 4. Webcam Capture

By clicking the camera button or using voice commands (`[ACTION: capture_camera]`), the assistant opens your webcam, captures a photo, and automatically attaches it as context for your next question.

### 5. Canvas Arcade Games

Ask April to play a game, and a retro **Snake Arcade Game** pops open inside a custom modal. Play directly using Arrow keys or WASD.

### 6. Long-Term Facts Memory

SQLite database (`memory.db`) remembers facts you tell April (e.g., _"Remember that I love Python"_). The LLM outputs `[MEMORIZE: <fact>]` to automatically save details, which are then injected into the system prompt context.

---

## 🧠 What We Learned in This Project

Building a local voice assistant on consumer hardware highlights several critical design and engineering patterns:

### 1. Asynchronous Speech Queuing is Mandatory for Voice Latency

Feeding raw token streams directly to a Text-to-Speech engine causes stilted, word-by-word robotic output. Waiting for the full LLM response causes a 5–15 second lag.

- **Takeaway**: The cleanest solution is buffering tokens and split-feeding them at **sentence-boundaries** into a background speech worker thread. This matches natural human pacing and reduces lag to sub-seconds.

### 2. Single-Pass Stream Tag Parsing is Highly Efficient

Using native LLM tool calling (JSON schemas) is slow and often fails on smaller local models (under 7B).

- **Takeaway**: Instructing the model to output bracketed tags (`[ACTION: ...]` and `[MEMORIZE: ...]`) during its regular output stream is extremely robust. The backend executes actions on the fly and strips tags before speaking, allowing even **1B/2B parameters models** to control your PC perfectly.

### 3. Web Technologies + App Mode is the Best Desktop Wrapper

Compiling heavy GUI binaries (like PySide/PyQt) is OS-sensitive, complex, and prone to driver crashes.

- **Takeaway**: Running a local FastAPI server and launching it in Edge/Chrome **App Mode** (`--app=http://localhost:8000`) is cross-platform, light, and gives a dedicated frameless app window without any layout distortion.

### 4. GPU VRAM Limits Dictate Local Model Choice

Running a model that exceeds your GPU's VRAM (e.g., running a 9.6GB model on a 6GB RTX 4050) causes memory spilling to CPU/RAM, slowing generation speeds by up to 10x.

- **Takeaway**: For a 6GB VRAM GPU, models between **1.5B and 7B** (like `gemma2:2b`, `llama3.2:3b`, or `qwen2.5:7b`) hit the absolute sweet spot, running fully in VRAM with high-speed generation.
  \*Created by Sai Vatsal
# Open-AI-April-
# Open-AI-April-
