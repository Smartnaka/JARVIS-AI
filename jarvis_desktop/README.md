# JARVIS AI — Native Windows 10/11 Desktop Assistant

JARVIS AI is a privacy-first, local Windows desktop personal assistant built with **Python 3.12** and **PySide6**. All primary language inference, speech recognition, voice synthesis, wake-word detection, and persistent memory operate **locally without paid APIs or subscriptions**.

---

## Architecture Overview

Business logic is cleanly decoupled from the PySide6 interface:

| Subsystem | Module Path | Responsibility |
| --- | --- | --- |
| Configuration | `jarvis/config.py` | Typed JSON settings in `%APPDATA%\JARVIS_AI\config.json` + `.env` overrides |
| Logging | `jarvis/logging_setup.py` | Rotating file log (`jarvis.log`) + live ring-buffer handler |
| Security & Permissions | `jarvis/security/permissions.py` | Risk classification (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), PowerShell safety guardrails, allowed-folder sandboxing, interactive approval gate |
| SQLite Memory | `jarvis/memory/database.py`, `memory_manager.py` | WAL-mode SQLite persistence for conversations, messages, long-term facts, preferences, task plans, and automation audit logs |
| AI Brain | `jarvis/brain/ollama_client.py`, `planner.py`, `orchestrator.py` | Local Ollama HTTP client (Qwen/Llama), multi-step task planning, JSON tool-call extraction, graceful offline recovery |
| Wake Word | `jarvis/voice/wake_word.py` | Local `openWakeWord` detection (`hey_jarvis`) with cooldown & fallback |
| Speech Recognition | `jarvis/voice/stt.py` | Local `Faster-Whisper` transcription with VAD filter and CPU/CUDA auto-detect |
| Voice Synthesis | `jarvis/voice/tts.py` | Local `Piper TTS` neural voice output with instant speech interruption |
| Voice Engine | `jarvis/voice/voice_engine.py` | State machine, RMS audio meter, mute & privacy controls, push-to-talk |
| Windows Automation | `jarvis/automation/windows_control.py`, `powershell.py` | App launch/close, VS Code integration, Explorer paths, active window API, screenshots, PyAutoGUI (`FAILSAFE=True`), validated PowerShell runner |
| System Monitoring | `jarvis/automation/system_monitor.py` | Real CPU, RAM, disk, battery, uptime, and process usage via `psutil` |
| Vision | `jarvis/automation/vision.py` | OpenCV camera snapshot capture and brightness/edge metrics |
| File Manager | `jarvis/files/file_manager.py` | Sandboxed search, list, read, write, create folder, move, and guarded delete |
| Web Integration | `jarvis/web/browser_integration.py` | Keyless DuckDuckGo HTML search, readable webpage extraction, default browser open |
| Developer Assistant | `jarvis/dev/dev_assistant.py` | Stack detection, project tree, source inspection, traceback analysis, Git commands, approved test/dev execution |
| Tool Registry | `jarvis/tools/registry.py` | Unified tool catalog with schema generation, permission checks, and SQLite audit logging |
| Desktop UI | `jarvis/ui/` | Dark obsidian/navy PySide6 interface with custom `QPainter` circular audio visualizer, async `QThread` workers, modal approval dialog, and 8 screens |

---

## 1. Windows 10/11 Quick Installation

### Option A: Automated PowerShell setup
Open PowerShell inside this folder:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup_windows.ps1
```

### Option B: Manual setup
1. Install **Python 3.12 (64-bit)** from https://www.python.org/downloads/windows/ and enable **Add python.exe to PATH**.
2. Create and activate a virtual environment:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
Copy-Item .env.example .env
```

---

## 2. Install Local AI & Voice Models

### A. Ollama (Qwen or Llama)
1. Download and install **Ollama for Windows**: https://ollama.com/download/windows
2. Pull a local model:
```powershell
# Recommended balanced local model (~4.7 GB)
ollama pull qwen2.5:7b

# Lightweight alternative for lower RAM laptops (~2.0 GB)
ollama pull llama3.2:3b
```
3. Verify Ollama is running:
```powershell
ollama list
```

### B. Faster-Whisper (Speech-to-Text)
- Downloads automatically on first transcription (`base.en` by default).
- Set `WHISPER_MODEL=small.en` in `.env` (or Settings) for higher accuracy, or `WHISPER_DEVICE=cuda` if you have an NVIDIA GPU with CUDA libraries.

### C. Piper TTS (Local Voice Synthesis)
1. Download a voice pair (`.onnx` AND `.onnx.json`) from the Piper voice repository (for example `en_US-lessac-medium.onnx` and `en_US-lessac-medium.onnx.json`).
2. Save both files into:
   ```text
   %APPDATA%\JARVIS_AI\models\piper\
   ```
3. Open **Settings** in JARVIS AI (or edit `.env`) and set `PIPER_MODEL_PATH` to the `.onnx` file path.

### D. openWakeWord ("Hey Jarvis")
- Installed via `requirements.txt`. On first enable inside the **Voice** screen, openWakeWord downloads its ONNX wake-word assets locally.
- Use **Mute Microphone** or **Privacy Mode** at any time to suspend microphone capture completely.

---

## 3. Verify & Run

Run dependency and Ollama diagnostics:
```powershell
.\.venv\Scripts\python.exe run.py --check
```

Run the unit test suite:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Launch the desktop application:
```powershell
.\.venv\Scripts\python.exe run.py
```

---

## 4. Security & Permission Model

JARVIS AI enforces a permission-based tool execution gate:
- **LOW**: Passive read-only operations (system stats, allowed folder read/search, web search, memory recall). Runs automatically.
- **MEDIUM**: Opening apps/VS Code/websites, screenshots, read-only PowerShell, Git commands. Prompts in `strict` mode.
- **HIGH**: Arbitrary PowerShell, closing apps, file write/move/delete, mouse/keyboard input, camera snapshot, running test/dev commands. Always prompts for explicit user approval with the exact command preview.
- **CRITICAL**: Destructive disk formatting, recursive system root deletion, registry wipes, encoded PowerShell payloads, download-and-execute pipelines, and shutdown commands are unconditionally blocked.

Every tool invocation — succeeded, denied, blocked, or errored — is recorded locally in SQLite and viewable in the **Activity Logs** screen.
