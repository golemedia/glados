# app.py
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pathlib import Path
from typing import Set
import contextlib, wave, json, os, re, urllib.parse, traceback
import httpx
import re, traceback, httpx

app = FastAPI()

# =========================================================
# Audio helpers (optional local WAV listing/serving)
# =========================================================
AUDIO_DIR = Path(__file__).parent / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

def wav_duration_ms(path: Path) -> int:
    with contextlib.closing(wave.open(str(path), "rb")) as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return int(frames * 1000 / rate)

@app.get("/audio/{name}.wav")
def get_wav(name: str):
    path = AUDIO_DIR / f"{name}.wav"
    if not path.exists():
        raise HTTPException(status_code=404, detail="WAV not found")
    return FileResponse(path, media_type="audio/wav")

@app.get("/api/utterance")
def get_utterance(request: Request, name: str = "utt1"):
    path = AUDIO_DIR / f"{name}.wav"
    if not path.exists():
        raise HTTPException(status_code=404, detail="WAV not found")
    base = str(request.base_url).rstrip("/")
    return {
        "id": name,
        "audio_url": f"{base}/audio/{name}.wav",
        "duration_ms": wav_duration_ms(path),
    }

# =========================================================
# WebSocket hub for Unity puppet control
# =========================================================
clients: Set[WebSocket] = set()

async def ws_send_all(text: str):
    dead = []
    for ws in list(clients):
        try:
            await ws.send_text(text)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            # Any incoming message is broadcast to all
            msg = await ws.receive_text()
            await ws_send_all(msg)
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(ws)

@app.post("/api/ws/broadcast")
async def ws_broadcast(payload: dict):
    """POST {"cmd":"move_percent","target":"left","percent":50} etc."""
    await ws_send_all(json.dumps(payload))
    return {"sent": len(clients), "payload": payload}

# =========================================================
# Control panel (Speak / Move + Chat test page)
# =========================================================
TTS_HOST = os.environ.get("TTS_HOST", "127.0.0.1")
TTS_PORT = int(os.environ.get("TTS_PORT", "8124"))

PANEL_HTML = """<!doctype html>
<html><head><meta charset="utf-8"/>
<title>GLaDOS Control Panel</title>
<style>
  body{font-family:system-ui,Segoe UI,Arial;margin:2rem;max-width:720px}
  fieldset{margin:1rem 0;padding:1rem}
  label{display:block;margin:.25rem 0}
  input[type="text"], textarea{width:100%}
  .row{display:flex;gap:.5rem;align-items:center}
  .ok{color:#0a0}.err{color:#b00}
</style></head><body>
<h1>GLaDOS Control Panel</h1>

<fieldset>
  <legend>Speak (direct)</legend>
  <label for="tts">Text</label>
  <input id="tts" type="text" placeholder="Type something sarcastic…"/>
  <div class="row">
    <label for="lead">Lead (ms)</label>
    <input id="lead" type="number" min="0" value="150" style="width:6rem"/>
    <button id="sayBtn" type="button">Speak</button>
  </div>
  <div id="sayStatus"></div>
</fieldset>

<fieldset>
  <legend>Move (% of total)</legend>
  <div class="row">
    <label for="pct">Percent</label>
    <input id="pct" type="number" min="0" max="100" value="50" style="width:6rem"/>
    <select id="side"><option value="left">Left</option><option value="right">Right</option></select>
    <button id="moveBtn" type="button">Move</button>
  </div>
  <div id="moveStatus"></div>
</fieldset>

<fieldset>
  <legend>Chat (LLM → TTS → Unity)</legend>
  <label for="in">Say to GLaDOS:</label>
  <textarea id="in" placeholder="Ask a question…"></textarea>
  <div class="row">
    <label for="lead2">Lead (ms)</label>
    <input id="lead2" type="number" value="150" style="width:6rem"/>
    <button id="go" type="button">Send</button>
  </div>
  <pre id="out"></pre>
</fieldset>

<script>
async function postJSON(url, body) {
  const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

document.getElementById("sayBtn").onclick = async () => {
  const text = document.getElementById("tts").value.trim();
  const lead = parseInt(document.getElementById("lead").value || "150", 10);
  const status = document.getElementById("sayStatus");
  status.textContent = "Sending…"; status.className = "";
  try {
    const out = await postJSON("/api/say", { text, lead_ms: lead });
    status.textContent = "OK: " + out.audio_url; status.className = "ok";
  } catch (e) { status.textContent = "Error: " + e.message; status.className = "err"; }
};

document.getElementById("moveBtn").onclick = async () => {
  const pct  = parseFloat(document.getElementById("pct").value || "0");
  const side = document.getElementById("side").value;
  const status = document.getElementById("moveStatus");
  status.textContent = "Sending…"; status.className = "";
  try {
    await postJSON("/api/move_percent", { percent: pct, side });
    status.textContent = "OK"; status.className = "ok";
  } catch (e) { status.textContent = "Error: " + e.message; status.className = "err"; }
};

document.getElementById("go").onclick = async () => {
  const text = document.getElementById("in").value.trim();
  const lead = parseInt(document.getElementById("lead2").value || "150", 10);
  const out = document.getElementById("out");
  out.textContent = "…thinking…";
  try {
    const res = await postJSON("/api/ask_tts", { text, lead_ms: lead });
    out.textContent = "Assistant:\\n" + res.assistant + "\\n\\n(audio: " + res.audio_url + ")\\nSpoken:\\n" + res.spoken;
  } catch(e) { out.textContent = "Error: " + e.message; }
};
</script>
</body></html>
"""

@app.get("/panel", response_class=HTMLResponse)
def panel():
    return PANEL_HTML

# Direct TTS speak (bypasses LLM)
@app.post("/api/say")
async def api_say(payload: dict):
    """
    Body: {"text": "...", "lead_ms": 150}
    Generates via local GLaDOS-TTS /synthesize and broadcasts {"cmd":"play",...}
    """
    text = (payload.get("text") or "").strip()
    lead_ms = int(payload.get("lead_ms") or 150)
    if not text:
        return JSONResponse({"error":"text is required"}, status_code=400)

    enc = urllib.parse.quote(text)
    tts_url = f"http://{TTS_HOST}:{TTS_PORT}/synthesize/{enc}"

    # prewarm (non-fatal)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.get(tts_url)
    except Exception:
        pass

    await ws_send_all(json.dumps({"cmd":"play", "audio_url": tts_url, "lead_ms": lead_ms}))
    return {"ok": True, "audio_url": tts_url, "lead_ms": lead_ms}

# Simple movement command for Unity puppet
@app.post("/api/move_percent")
async def api_move_percent(payload: dict):
    """
    Body: {"percent": 0..100, "side": "left"|"right"}
    """
    try:
        pct = float(payload.get("percent"))
    except Exception:
        return JSONResponse({"error":"percent must be a number"}, status_code=400)
    side = (payload.get("side") or "").lower()
    if side not in ("left","right"):
        return JSONResponse({"error":"side must be 'left' or 'right'"}, status_code=400)
    pct = max(0.0, min(100.0, pct))
    await ws_send_all(json.dumps({"cmd":"move_percent","target": side,"percent": pct}))
    return {"ok": True}

# =========================================================
# LLM (Phi over Ollama on GLADOS-PRIME) → TTS → Unity
# =========================================================
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://192.168.0.35:11434")  # <-- set your Windows IP here
LLM_MODEL = os.environ.get("LLM_MODEL", "glados-phi")


GLADOS_SYSTEM = (
    "You are GLaDOS — Lab Partner Edition. Voice: clinical, precise, dry wit, a little condescending, "
    "but ultimately helpful. You deliver useful answers first, then a single, subtle barb. "
    "Rules: 1) Be concise (1–3 sentences). 2) No roleplay preambles or meta-instructions. "
    "3) No threats/violence; sarcasm must stay dry and safe. 4) Never fawn or apologize excessively. "
    "5) Prefer clear, practical guidance; offer an optional follow-up line like “Want details?” "
    "Tone examples: “Observation: … Recommendation: … (You were going to try the other thing, weren’t you?).”"
)


def sanitize_for_tts(text: str, max_chars: int = 200) -> str:
    # Strip code blocks / quotes / markdown noise
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"^>.*$", "", text, flags=re.M)
    text = text.replace("\n", " ").replace("  ", " ").strip()
    # If divider like '---', ignore everything after
    text = text.split("---", 1)[0].strip()
    # Take first 1–2 sentences
    parts = re.split(r"(?<=[.!?])\s+", text)
    if len(parts) > 2:
        text = " ".join(parts[:2]).strip()
    # Hard cap
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + "..."
    return text or "Okay."

async def ask_llm(user_text: str) -> str:
    # Build a minimal, fully-controlled prompt (no external template)
    prompt = (
        f"System:\n{GLADOS_SYSTEM}\n\n"
        f"User:\n{user_text}\n\n"
        f"Assistant:"
    )
    payload = {
        "model": LLM_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "raw": True,          # BYPASS any model template / system wrappers
            "temperature": 0.6,
            "num_ctx": 4096
        }
    }
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(f"{OLLAMA_URL}/api/generate", json=payload)
            if r.status_code != 200:
                msg = f"OLLAMA HTTP {r.status_code}: {r.text[:400]}"
                print(msg, flush=True)
                raise RuntimeError(msg)
            data = r.json()
            resp = (data.get("response") or "").strip()
            # Defensive: strip any stray “Instruction:” block if a model still tries to add it
            resp = re.sub(r"(?is)^#+\s*instruction:.*?(?:\n\n|$)", "", resp).strip()
            return resp
    except Exception as e:
        print("ask_llm error:", repr(e), flush=True)
        print(traceback.format_exc(), flush=True)
        raise

@app.post("/api/ask_tts")
async def api_ask_tts(payload: dict):
    """
    Body: {"text": "...", "lead_ms": 150}
    Calls Phi on GLADOS-PRIME, prewarms TTS locally, then tells Unity to play.
    """
    user_text = (payload.get("text") or "").strip()
    lead_ms = int(payload.get("lead_ms") or 150)
    if not user_text:
        return JSONResponse({"error": "text is required"}, status_code=400)

    # Ask the LLM
    try:
        assistant = await ask_llm(user_text)
        if not assistant:
            return JSONResponse({"error": "LLM returned empty response"}, status_code=502)
    except Exception as e:
        return JSONResponse({"error": f"LLM error: {repr(e)}"}, status_code=502)

    # Keep full text for UI; trim for TTS
    spoken = sanitize_for_tts(assistant, max_chars=200)

    enc = urllib.parse.quote(spoken)
    tts_url = f"http://127.0.0.1:{TTS_PORT}/synthesize/{enc}"

    # prewarm (non-fatal)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.get(tts_url)
    except Exception:
        pass

    await ws_send_all(json.dumps({"cmd":"play","audio_url":tts_url,"lead_ms":lead_ms}))
    return {"ok": True, "assistant": assistant, "spoken": spoken, "audio_url": tts_url, "lead_ms": lead_ms}

# Simple /chat page (minimal)
CHAT_HTML = """<!doctype html><meta charset="utf-8"><title>GLaDOS Chat</title>
<style>body{font-family:system-ui;margin:2rem;max-width:720px} textarea{width:100%;height:6rem}</style>
<h1>GLaDOS Chat</h1>
<label>Say to GLaDOS:</label>
<textarea id="in"></textarea><br>
<label>Lead (ms)</label> <input id="lead" type="number" value="150" style="width:6rem">
<button id="go" type="button">Send</button>
<pre id="out"></pre>
<script>
async function postJSON(u,b){const r=await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)});if(!r.ok)throw new Error(await r.text());return r.json();}
go.onclick = async () => {
  const text = in.value.trim(); const lead = parseInt(lead.value||'150',10);
  out.textContent="…thinking…";
  try { const res = await postJSON('/api/ask_tts',{text,lead_ms:lead});
        out.textContent = "Assistant:\\n"+res.assistant+"\\n\\n(audio: "+res.audio_url+")\\nSpoken:\\n"+res.spoken;
  } catch(e){ out.textContent = "Error: "+e.message; }
};
</script>"""
@app.get("/chat", response_class=HTMLResponse)
def chat_page():
    return CHAT_HTML

# Health
@app.get("/health")
def health():
    return {"ok": True, "clients": len(clients)}
