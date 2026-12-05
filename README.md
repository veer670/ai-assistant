# J.A.R.V.I.S. — Personal AI Voice Assistant

A voice assistant that runs on your own PC at **http://localhost:5050**.
Talk to it in English, Hindi or Hinglish. It answers by voice and can open apps, play YouTube, search Google and lock your PC.

## How it works

```
Mic (Chrome speech recognition) → server.py → Gemini / Ollama (brain) → action on PC → spoken reply
```

| File | What it does |
|---|---|
| `server.py` | FastAPI backend: brain calls, PC actions, memory |
| `static/index.html` | The JARVIS screen: orb, mic, wake word, chat |
| `.env` | Your API key and settings (never pushed to GitHub) |
| `memory/history.json` | Last 20 messages so JARVIS remembers context |
| `start.ps1` | One-click start |
| `sync.ps1` | One-click save to GitHub |

## Run

```powershell
.\start.ps1
```
First run creates `.env`: paste your free key from https://aistudio.google.com/apikey and run again.

## Use
- Click the orb (or press **Space**) and speak.
- Turn **Wake word: ON** and say *"Jarvis, open notepad"*.
- Try: "open calculator", "play Arijit Singh on YouTube", "search weather in Bengaluru", "aaj kya date hai", "lock my PC".

## Add your own apps
Edit the `APPS` list in `server.py`, e.g. `"discord": "discord:"`.

## Offline brain (optional)
Install Ollama, run `ollama pull llama3.2:3b`, and leave `GEMINI_API_KEY` empty.
