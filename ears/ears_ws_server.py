#!/usr/bin/env python3
"""
ears_ws_server.py — GLaDOS ears WS bridge (glados00)

Protocol (matches prime_stream_client.py):
  → JSON {type:"hello", client, token?, format:{sr,ch,sw}}  # or legacy: rate/channels/width
  ← JSON {type:"ack", for:"hello"}

  → JSON {type:"utt_start"}
  ← JSON {type:"ack", for:"utt_start"}
  → (binary) 20 ms PCM frames, int16 mono @ sr
  → JSON {type:"utt_end"}

  # Server does STT via whisper.cpp *hot* HTTP server (kept in RAM)
  #   POST http://127.0.0.1:9000/inference  form: file=@utt.wav
  ← JSON {type:"intent", name, conf, slots, text}

Tunable via env:
  BIND_HOST           (default "127.0.0.1")
  BIND_PORT           (default "8765")
  GLADOS_EARS_TOKEN   (shared secret; if set, required in hello.token)
  WHISPER_HTTP_URL    (default "http://127.0.0.1:9000/inference")  # whisper.cpp hot server
  SAVE_DIR            (default "~/ears_ws/captures")
  DEBUG_SAVE          (default "~/ears_ws/last_utt.wav")
  MIN_UTT_BYTES       (default 1200)  # ignore extremely tiny captures
"""

from __future__ import annotations
import os, sys, json, time, wave, asyncio, tempfile
from pathlib import Path
from typing import Optional

import websockets
import aiohttp

# ---------- config ----------
BIND_HOST   = os.getenv("BIND_HOST", "127.0.0.1")
BIND_PORT   = int(os.getenv("BIND_PORT", "8765"))
TOKEN       = os.getenv("GLADOS_EARS_TOKEN", "").strip()
WH_HTTP_URL = os.getenv("WHISPER_HTTP_URL", "http://127.0.0.1:9000/inference")

SAVE_DIR    = Path(os.getenv("SAVE_DIR", "~/ears_ws/captures")).expanduser()
DEBUG_SAVE  = Path(os.getenv("DEBUG_SAVE", "~/ears_ws/last_utt.wav")).expanduser()
MIN_UTT_B   = int(os.getenv("MIN_UTT_BYTES", "1200"))

SAVE_DIR.mkdir(parents=True, exist_ok=True)
DEBUG_SAVE.parent.mkdir(parents=True, exist_ok=True)

# ---------- helpers ----------
def write_wav_mono16(path: Path, raw: bytes, rate: int):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)   # int16
        wf.setframerate(rate)
        wf.writeframes(raw)

async def stt_hot_http(session: aiohttp.ClientSession, wav_path: Path) -> str:
    """Send wav to whisper.cpp HTTP server /inference, return text or ''."""
    try:
        form = aiohttp.FormData()
        form.add_field("file", wav_path.read_bytes(), filename="utt.wav", content_type="audio/wav")
        async with session.post(WH_HTTP_URL, data=form, timeout=30) as r:
            if r.status == 200:
                j = await r.json()
                return (j.get("text") or "").strip()
            txt = await r.text()
            print(f"[stt] whisper-server HTTP {r.status}: {txt[:200]}")
            return ""
    except Exception as e:
        print(f"[stt] whisper-server error: {e}")
        return ""

# ---------- WS handler ----------
async def handle_client(ws, *args):
    path = getattr(ws, "path", "/")
    print(f"[ws] connect path={path} from {ws.remote_address}")

    # ---- hello ----
    try:
        hello = await ws.recv()
        obj = json.loads(hello)
        if obj.get("type") != "hello":
            await ws.close(code=4000, reason="need hello first"); return
        if TOKEN and obj.get("token","") != TOKEN:
            await ws.close(code=4001, reason="bad token"); return

        fmt = obj.get("format") or {}
        rate = int(fmt.get("sr") or obj.get("rate") or 16000)
        ch   = int(fmt.get("ch") or obj.get("channels") or 1)
        sw   = int(fmt.get("sw") or obj.get("width") or 2)

        if ch != 1 or sw != 2:
            print(f"[warn] client format not mono/16-bit: ch={ch} sw={sw}; continuing")

        await ws.send(json.dumps({"type":"ack", "for":"hello"}))
        print(f"[ws] hello ok: {obj.get('client','?')} {rate}Hz ch={ch} sw={sw}")

    except Exception as e:
        print(f"[ws] hello error: {e}")
        await ws.close(code=4000, reason="bad hello")
        return

    # ---- main loop ----
    have_utt = False
    buf = bytearray()
    t0 = 0.0

    # single shared HTTP session for this connection
    async with aiohttp.ClientSession() as session:
        try:
            while True:
                msg = await ws.recv()

                # binary audio frames
                if isinstance(msg, (bytes, bytearray)):
                    if have_utt:
                        buf += msg
                    continue

                # text control
                try:
                    ctrl = json.loads(msg)
                except Exception:
                    print(f"[ws] non-JSON text: {msg[:80]}")
                    continue

                t = ctrl.get("type")

                if t == "utt_start":
                    have_utt = True
                    buf.clear()
                    t0 = time.time()
                    await ws.send(json.dumps({"type":"ack","for":"utt_start"}))

                elif t == "utt_end":
                    if not have_utt:
                        continue
                    have_utt = False
                    dur_ms = int((time.time() - t0) * 1000)
                    print(f"[utt] end bytes={len(buf)} dur={dur_ms}ms")

                    # too small? treat as silence
                    if len(buf) < MIN_UTT_B:
                        await ws.send(json.dumps({"type":"intent","name":"silence","conf":0.0,"slots":{},"text":""}))
                        continue

                    # persist WAVs
                    with tempfile.TemporaryDirectory() as td:
                        td = Path(td)
                        wav_path = td / "utt.wav"
                        write_wav_mono16(wav_path, bytes(buf), rate=rate)
                        write_wav_mono16(DEBUG_SAVE, bytes(buf), rate=rate)
                        print(f"[utt] saved {DEBUG_SAVE}")

                        # STT via hot whisper-server
                        text = await stt_hot_http(session, wav_path)

                    # ship result
                    name = "utterance" if text else "silence"
                    await ws.send(json.dumps({"type":"intent","name":name,"conf":0.0 if not text else None,"slots":{},"text":text}))
                else:
                    # passthrough / unknown control
                    print(f"[ws] control: {ctrl}")

        except websockets.ConnectionClosed:
            print("[ws] closed OK")
        except Exception as e:
            print(f"[ws] handler error: {e}")
            try:
                await ws.close()
            except:
                pass

# ---------- server bootstrap ----------
async def main():
    print(f"[srv] glados-ears WS on {BIND_HOST}:{BIND_PORT}")
    print(f"[srv] whisper hot URL: {WH_HTTP_URL}")
    async with websockets.serve(
        handle_client, BIND_HOST, BIND_PORT,
        max_size=None, ping_interval=20, ping_timeout=20
    ):
        await asyncio.Future()  # run forever

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
