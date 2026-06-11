# 🎙️ April: Local Offline Voice Assistant & Mascot Companion

[![GitHub stars](https://img.shields.io/github/stars/SaiVatsal/Open-AI-April-?style=for-the-badge&color=FF003C)](https://github.com/SaiVatsal/Open-AI-April-/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/SaiVatsal/Open-AI-April-?style=for-the-badge&color=8A2BE2)](https://github.com/SaiVatsal/Open-AI-April-/network/members)
[![License](https://img.shields.io/github/license/SaiVatsal/Open-AI-April-?style=for-the-badge&color=blue)](LICENSE)
[![Lint Codebase](https://github.com/SaiVatsal/Open-AI-April-/actions/workflows/lint.yml/badge.svg)](https://github.com/SaiVatsal/Open-AI-April-/actions/workflows/lint.yml)

April is a **100% private, offline voice assistant** with a premium glassmorphic overlay interface and an **interactive animated Rive mascot companion**. Running entirely on your desktop using Python, Vosk, and local models (via Ollama), April executes terminal actions, synchronizes knowledge to Obsidian, controls your PC, and talks back to you in real-time.

---

## 🖼️ User Interface & Mascot Companion

### Centered Conversational Flow
The left terminal console has been completely removed to deliver a clean, focused, **2-column layout** showing the interactive mascot visualizer and chat log on the left, and a slide-out settings drawer on the right.

| 🖥️ Main Dashboard (Mascot Idle) | ⚙️ Settings Sidebar Toggled |
| :---: | :---: |
| ![Main Dashboard](media/dashboard.png) | ![Settings Sidebar](media/settings.png) |

---

## ✨ Premium Features & Capabilities

*   🤖 **Interactive Rive Mascot Companion**: Features the official Rive Mascot robot (`tiny_mascot.riv`). Powered by the Rive Web Canvas SDK, the robot blinks, reacts with specific poses based on tool/state changes (idle, thinking, listening, reading books, writing code), and uses real-time lip-sync mouth movements (`viseme` codes) matching the audio output.
*   🔒 **100% Offline & Private**: Zero cloud dependencies. Your voice transcription, LLM processing, and speech generation are processed locally on your hardware.
*   🧠 **Obsidian Sync Vault**: Memories and personal facts are stored in a local SQLite database (`memory.db`) and automatically synchronized into an Obsidian-compatible Markdown vault at `vault/Personal Facts.md`.
*   🥤 **TokenJuice Context Compaction**: Automatically strips ANSI codes, filters Git noise, and truncates large stdout results (preserving head & tail lines) to keep the context window small and Ollama inference speeds lightning-fast.
*   ⚡ **Process priority boosting**: Automatically configures Windows CPU priorities on launch, running the python assistant at **High priority** and Ollama service at **Above Normal priority** to ensure smooth, lag-free voice execution under load.
*   🛠️ **Multi-Turn Agent Loop**: If local models output tool commands, April executes them recursively (up to 4 turns), feeds the observations back, and speaks the final synthesized answer.
*   🎮 **Webcam Vision & Games**: Ask April to capture your webcam for visual context or play an integrated canvas-based **Snake Arcade Game** directly within the app.

---

## 🛠️ Project Structure

```
c:\Open April\
├── backend/
│   ├── app.py              # Main FastAPI server, WebSocket, and agent loop
│   ├── config.py           # Configuration manager (config.json)
│   ├── stt.py              # Speech-to-Text utilizing sounddevice & Vosk
│   ├── tts.py              # Text-to-Speech stream thread (pyttsx3)
│   ├── ollama_client.py    # Local LLM connector & Ollama auto-starter
│   ├── actions.py          # PC control execution methods (winget, shell commands)
│   ├── memory.py           # sqlite3 database facts memory manager
│   ├── tokenjuice.py       # Context compaction utility
│   └── file_reader.py      # PDF, Image base64, and Text file parsing
├── frontend/
│   ├── index.html          # Core markup structure & game modals
│   ├── index.css           # Premium Glassmorphic custom theme
│   ├── main.js             # UI controls, WebSockets, Rive loader, & Snake game
│   └── tiny_mascot.riv     # Official Rive Mascot asset
├── media/                  # Dashboard and UI screenshots
├── vault/
│   └── Personal Facts.md   # Obsidian-style synced Markdown wiki
├── run.bat                 # Bootstrapper command file
├── run.py                  # Python virtualenv & dependency manager
└── requirements.txt        # Backend dependencies
```

---

## 🚀 Quick Start Guide

### Prerequisites

1. **Ollama**: Download and install from [ollama.com](https://ollama.com/).
2. **Pull a Model**: For standard hardware, pull a lightweight model like `gemma:2b` or `qwen2.5-coder:1.5b`. For the smart sweet spot, pull `qwen2.5:7b`:
   ```bash
   ollama pull gemma:2b
   ```
3. **Python**: Ensure Python 3.10+ is installed on your system.

### Launching the Assistant

To configure the environment and launch, simply run the batch launcher:

```powershell
./run.bat
```

_The bootstrapper automatically configures the Python virtual environment (`.venv`), updates dependencies, starts the Ollama server, downloads the offline Vosk speech model, and opens the assistant in Microsoft Edge App Mode._

---

## 💡 Engineering Takeaways

1. **Sentence-Boundary Audio Streaming**: Streaming tokens block-by-block causes robotic output, while waiting for the full response creates huge latency. Splitting token streams on sentence boundaries and feeding them to a background worker thread reduces startup delay to under **1 second** with natural pacing.
2. **Robust Single-Pass Tag Parsing**: Standard LLM JSON schemas are slow and fail on small local models. Injecting tool tags (`[ACTION: ...]` and `[MEMORIZE: ...]`) during streaming is highly robust and allows even **1.5B/2B parameter models** to reliably control your PC.
3. **Frameless Edge App Mode**: Creating compiled GUI binaries (PySide/PyQt) is OS-sensitive. Running a local FastAPI server and launching it in Microsoft Edge App Mode (`--app=http://localhost:8000`) provides a lightweight, dedicated, frameless window with zero rendering issues.

---

\*Created by **Sai Vatsal**
