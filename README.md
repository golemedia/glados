# GLaDOS Voice Assistant

A personal AI assistant built around the voice and personality of GLaDOS from Valve's *Portal* game series. This project combined local LLMs, custom text-to-speech, speech recognition, MQTT-based component messaging, Home Assistant integration, and a physical hardware "body" — including a Raspberry Pi-controlled animated eye.

This was a passion project, not a production system. The goal was to build something genuinely immersive. Parts of it worked well. Parts hit hardware limits. It was eventually shelved when the available local LLM technology couldn't produce responses fast enough to feel natural in a voice conversation. The code and documentation are preserved here as a record of the build.

---

## What Was Actually Working

- **GLaDOS voice** — Custom TTS using Style-Bert-VITS2 with a trained GLaDOS voice model. Accurate, expressive, and genuinely unsettling. Audio samples in [`/samples`](./samples/).
- **Speech recognition** — Wake-word detection ("hey GLaDOS") via a trained model, with continuous listening via ReSpeaker microphone array
- **Local LLM responses** — Ollama-hosted models provided conversational responses (later replaced with API-based models due to thermal throttling on the host hardware)
- **MQTT messaging backbone** — All components communicated via MQTT, allowing the system to be distributed across hardware
- **Home Assistant integration** — GLaDOS could query and control smart home devices by voice
- **Physical eye** — A Raspberry Pi-controlled OLED/GC9A01 display mounted in a custom enclosure, with animated reactions synchronized to speech
- **Skill system** — Modular skills loaded at runtime: jokes, weather, Home Assistant commands, Magic 8 Ball, custom greetings
- **Elite Dangerous co-pilot** — Integration with the game's journal parser for event callouts and keystroke injection for in-game commands (documented separately in the EDSimpit project)

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    MQTT Broker                          │
│           (GLaDOS/#, CORE/#, system_status/#)           │
└────┬────────────┬──────────────┬────────────┬───────────┘
     │            │              │            │
  ┌──▼──┐    ┌───▼───┐    ┌─────▼────┐  ┌───▼───┐
  │CORE │    │  TTS  │    │  Ears    │  │  Eye  │
  │     │    │Server │    │(STT/WS)  │  │ (RPi) │
  │LLM  │    │       │    │          │  │       │
  │Logic│    │Style- │    │Whisper / │  │GC9A01 │
  │     │    │Bert-  │    │ReSpeaker │  │Display│
  │     │    │VITS2  │    │          │  │       │
  └─────┘    └───────┘    └──────────┘  └───────┘
     │
  ┌──▼──────────────┐
  │  Skill System   │
  │  - Home Assist. │
  │  - Jokes        │
  │  - Greetings    │
  │  - Magic 8 Ball │
  └─────────────────┘
```

The MQTT backbone meant each component could be developed, restarted, or replaced independently. The core assistant logic published commands and subscribed to responses without knowing the implementation details of TTS, STT, or hardware.

---

## Repository Structure

```
glados/
├── core/                   # Main assistant logic
│   ├── glados_CORE.py      # Central coordinator — MQTT subscriptions, command routing
│   ├── glados_dna.py       # Personality and response generation
│   ├── glados_functions.py # Core function library
│   ├── gladosTTS.py        # TTS interface
│   ├── gladosHA.py         # Home Assistant API integration
│   ├── gladosSerial.py     # Serial communication (eye, servos)
│   ├── gladosServo.py      # Pololu Maestro servo controller
│   ├── glados_respeaker.py # ReSpeaker microphone array
│   ├── glados_CAM_server.py# Camera/facial detection server
│   ├── skills/             # Modular skill plugins
│   ├── wakeword/           # Wake word detection model
│   ├── templates/          # Flask web interface templates
│   └── settings.env.sample # Configuration template
│
├── tts-server/             # Style-Bert-VITS2 TTS service
│   ├── server_fastapi.py   # FastAPI server with save/play flags
│   ├── stylebert.service   # systemd service definition
│   ├── bootstrap_stylebert_tts.sh  # Full setup script
│   └── setup_recovery_guide.md    # Step-by-step setup documentation
│
├── tts-engine/             # Earlier TTS implementation
│   ├── engine.py           # Inference engine
│   └── utils/              # Text processing utilities
│
├── ears/
│   └── ears_ws_server.py   # WebSocket server for STT input
│
├── api/
│   └── app.py              # External API endpoint
│
├── arduino/
│   └── MV_GLaDOS_GC9A01/   # Eye display firmware (GC9A01 round display)
│       ├── MV_GLaDOS_GC9A01.ino
│       └── Aperture.h
│
├── samples/                # GLaDOS voice output samples (WAV)
│   └── *.wav               # Custom voicemail recordings
│
└── assets/                 # Reference images
```

---

## The Voice

The TTS pipeline went through two major versions:

**Version 1 — `tts-engine/`:** A lightweight custom engine using pretrained GLaDOS phoneme models (`.pt` files). Fast, CPU-friendly, but limited expressiveness.

**Version 2 — `tts-server/`:** Style-Bert-VITS2 with a community-trained GLaDOS voice model (`Portal_GLaDOS_v1`). Significantly more natural and expressive. Runs as a FastAPI service with GPU acceleration. Supports multiple style presets: Neutral, Standard, Deep, Light, Standard_02.

The model files are not included in this repository due to size. The `tts-server/bootstrap_stylebert_tts.sh` script handles installation and model download.

Listen to the output in [`/samples`](./samples/) — these are actual recordings from the working TTS system.

---

## The Hardware

- **Primary server (avatar00):** Ubuntu Server 24.04, AMD FX-8350, 24GB RAM, NVIDIA GTX 970 (CUDA-enabled for TTS inference)
- **Eye controller:** Raspberry Pi driving a GC9A01 round LCD. Animated reactions synchronized to GLaDOS responses via MQTT/serial. Arduino firmware in `/arduino`.
- **Microphone:** ReSpeaker microphone array for directional audio pickup
- **Physical body:** Partial build based on community GLaDOS 3D model files. Scale and printer bed size created blockers that stalled the physical build.

---

## Why It Was Shelved

Local LLM response latency was the ceiling. At the time, generating a conversational response on available hardware took long enough that the voice interaction felt broken. The TTS and STT components worked well; the bottleneck was the reasoning layer.

With the current generation of small local models (and API-based inference now cheap enough for personal projects), this project is worth revisiting.

---

## Configuration

Copy `core/settings.env.sample` to `core/settings.env` and fill in your values:

```bash
cp core/settings.env.sample core/settings.env
```

Key settings:
- `TRIGGERWORD` — wake word (default: "hey glados")
- `MQTT_HOST` / `MQTT_USER` / `MQTT_PASS` — MQTT broker credentials
- `HOME_ASSISTANT_ADDRESS` / `HOME_ASSISTANT_TOKEN` — HA integration
- `EYE_SERIAL_PORT` — serial port for the eye controller

---

## Attribution & Source Projects

This project was not built from scratch. It began as a fork and heavy modification of open-source work by [@nerdaxic](https://github.com/nerdaxic):

- **[glados-voice-assistant](https://github.com/nerdaxic/glados-voice-assistant)** — The backbone of the `core/` directory. The original project provided the foundational voice assistant framework, TTS/STT integration patterns, wake word detection, and the skill system structure. This fork extended it with an MQTT-based messaging architecture, Home Assistant integration via a separate module, Pololu Maestro servo control, ReSpeaker microphone support, a camera/facial detection server, and Elite Dangerous co-pilot integration.

- **[glados-tts](https://github.com/nerdaxic/glados-tts)** — The first TTS implementation (`tts-engine/`) is based directly on this project. It was later replaced with a Style-Bert-VITS2 setup using a community-trained GLaDOS voice model for significantly improved expressiveness.

The `tts-server/` directory, `ears/` WebSocket server, `api/`, and Arduino eye firmware were written independently for this build.

---

## Related Projects

- **EDSimpit** — The Elite Dangerous cockpit build that GLaDOS was integrated with as a co-pilot
- **DownTime** — A later project using the same local-server infrastructure with Gemini API for job search automation
