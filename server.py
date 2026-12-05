"""
JARVIS - Personal AI Voice Assistant (backend)
Run:  python -m uvicorn server:app --port 5050
Open: http://localhost:5050
"""
import datetime
import json
import os
import platform
import re
import subprocess
import urllib.parse
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b").strip()
USER_NAME = os.getenv("USER_NAME", "Sir").strip()
HISTORY_FILE = BASE / "memory" / "history.json"
MAX_HISTORY = 20  # messages kept as context

IS_WINDOWS = platform.system() == "Windows"

# ---------------------------------------------------------------- apps
# Only these apps can be opened (safe whitelist). Add your own here.
APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "task manager": "taskmgr.exe",
    "chrome": "chrome",
    "edge": "msedge",
    "vs code": "code",
    "vscode": "code",
    "settings": "ms-settings:",
    "spotify": "spotify:",
    "whatsapp": "whatsapp:",
    "camera": "microsoft.windows.camera:",
}

SYSTEM_PROMPT = """You are JARVIS, a witty, loyal personal AI assistant (like Tony Stark's JARVIS).
Address the user as "{user}". Current date & time: {now}.
The user may speak English, Hindi or Hinglish - reply in the same language style they used.
Keep replies SHORT (1-2 sentences) because they will be spoken aloud. No markdown, no emojis.

You can control the user's Windows PC. ALWAYS answer with ONLY a JSON object, nothing else:
{{"reply": "<what you say>", "action": <null or {{"type": "<type>", "value": "<value>"}}>}}

Action types:
- "open_app": value = one of: {apps}
- "open_url": value = a full https:// URL
- "youtube":  value = what to search/play on YouTube
- "google":   value = what to search on Google
- "lock":     value = "" (locks the PC)
Use null when no action is needed (normal chat, questions, time/date)."""


# ---------------------------------------------------------------- memory
def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))[-MAX_HISTORY:]
    except Exception:
        return []


def save_history(history):
    HISTORY_FILE.parent.mkdir(exist_ok=True)
    HISTORY_FILE.write_text(
        json.dumps(history[-MAX_HISTORY:], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def system_prompt():
    now = datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
    return SYSTEM_PROMPT.format(user=USER_NAME, now=now, apps=", ".join(sorted(set(APPS))))


# ---------------------------------------------------------------- brains
_auto_model = None  # model picked automatically when the configured one doesn't exist


def pick_gemini_model(client):
    """Ask Google which models this key can use and choose the newest stable Flash."""
    names = []
    for m in client.models.list():
        actions = getattr(m, "supported_actions", None) or []
        if actions and "generateContent" not in actions:
            continue
        names.append(m.name.split("/")[-1])
    skip = ("image", "tts", "live", "audio", "embedding", "robotics", "computer")
    flash = [n for n in names if "flash" in n and not any(s in n for s in skip)]
    stable = [n for n in flash if not any(s in n for s in ("preview", "exp", "lite"))]
    pool = stable or flash or names
    if not pool:
        raise RuntimeError("No Gemini models available for this API key.")

    def version(n):
        nums = re.findall(r"\d+(?:\.\d+)?", n)
        return float(nums[0]) if nums else 0.0

    pool.sort(key=lambda n: (version(n), -len(n)), reverse=True)
    return pool[0]


def current_gemini_model():
    return _auto_model or GEMINI_MODEL


def ask_gemini(history):
    global _auto_model
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=GEMINI_API_KEY)
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in history
    ]
    config = types.GenerateContentConfig(
        system_instruction=system_prompt(),
        response_mime_type="application/json",
    )
    try:
        resp = client.models.generate_content(model=current_gemini_model(), contents=contents, config=config)
    except Exception as e:
        if "404" not in str(e) and "NOT_FOUND" not in str(e):
            raise
        _auto_model = pick_gemini_model(client)
        print(f"[JARVIS] '{GEMINI_MODEL}' not available - using '{_auto_model}' instead")
        resp = client.models.generate_content(model=_auto_model, contents=contents, config=config)
    return resp.text or ""


def ask_ollama(history):
    msgs = [{"role": "system", "content": system_prompt()}] + history
    r = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={"model": OLLAMA_MODEL, "messages": msgs, "stream": False, "format": "json"},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def ollama_running():
    try:
        requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        return True
    except Exception:
        return False


def reload_env():
    """Re-read .env on every request, so editing the key needs no restart."""
    global GEMINI_API_KEY, GEMINI_MODEL, OLLAMA_URL, OLLAMA_MODEL, USER_NAME
    load_dotenv(BASE / ".env", override=True)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
    OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").strip()
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b").strip()
    USER_NAME = os.getenv("USER_NAME", "Sir").strip() or "Sir"


def which_brain():
    reload_env()
    if GEMINI_API_KEY:
        return "gemini"
    if ollama_running():
        return "ollama"
    return None


def parse_reply(raw):
    """LLM should return JSON; be forgiving if it doesn't."""
    raw = (raw or "").strip()
    match = re.search(r"\{.*\}", raw, re.S)
    if match:
        try:
            data = json.loads(match.group(0))
            return str(data.get("reply", "")).strip(), data.get("action")
        except json.JSONDecodeError:
            pass
    return raw, None


# ---------------------------------------------------------------- actions
def launch(target):
    if not IS_WINDOWS:
        return False
    if target.endswith(":"):  # URI apps like ms-settings:
        os.startfile(target)
    else:
        subprocess.Popen(f'start "" {target}', shell=True)
    return True


def run_action(action):
    """Returns a short note about what was done (shown in UI), or None."""
    if not isinstance(action, dict):
        return None
    kind = str(action.get("type", "")).lower()
    value = str(action.get("value", "")).strip()

    if kind == "open_app":
        target = APPS.get(value.lower())
        if not target:
            return f"App '{value}' is not in my list (add it in APPS in server.py)."
        return f"Opened {value}" if launch(target) else "Opening apps works only on Windows."
    if kind == "open_url" and value.startswith(("http://", "https://")):
        webbrowser.open(value)
        return f"Opened {value}"
    if kind == "youtube" and value:
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(value))
        return f"YouTube: {value}"
    if kind == "google" and value:
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(value))
        return f"Google: {value}"
    if kind == "lock":
        if IS_WINDOWS:
            subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
            return "PC locked"
        return "Locking works only on Windows."
    return None


# ---------------------------------------------------------------- API
app = FastAPI(title="JARVIS")


class ChatIn(BaseModel):
    text: str


@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/api/status")
def status():
    brain = which_brain()
    model = current_gemini_model() if brain == "gemini" else OLLAMA_MODEL if brain == "ollama" else None
    return {"brain": brain, "model": model, "user": USER_NAME}


@app.post("/api/chat")
def chat(body: ChatIn):
    text = body.text.strip()
    if not text:
        return {"reply": "", "action_note": None}

    brain = which_brain()
    if not brain:
        return {
            "reply": "My brain is offline. Add a Gemini API key in the .env file, or start Ollama.",
            "action_note": None,
            "error": True,
        }

    history = load_history()
    history.append({"role": "user", "content": text})
    try:
        raw = ask_gemini(history) if brain == "gemini" else ask_ollama(history)
    except Exception as e:  # show the real reason in the UI
        return {"reply": "Sorry, I could not reach my brain.", "action_note": str(e)[:300], "error": True}

    reply, action = parse_reply(raw)
    note = run_action(action)
    history.append({"role": "assistant", "content": json.dumps({"reply": reply, "action": action}, ensure_ascii=False)})
    save_history(history)
    return {"reply": reply, "action_note": note}


@app.post("/api/reset")
def reset():
    save_history([])
    return {"ok": True}


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
