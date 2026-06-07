# Style-Bert-VITS2 TTS (GLaDOS) — Setup & Recovery Guide
_Last updated: 2025-09-03 14:03 UTC_

This guide captures the exact steps we used to go from a fresh Ubuntu Server install
to a working **Style-Bert-VITS2-API** service with:
- **GLaDOS voice** model loaded
- FastAPI server on **port 8000**
- Flags to **save WAV** and **play locally** on the Linux host
- Systemd service (auto-start on boot)
- GPU acceleration (NVIDIA)

> Tested on **Ubuntu 24.04 LTS (Server)** + **NVIDIA GeForce GTX 970**.

---

## 1) System prep

```bash
# Update base OS
sudo apt update && sudo apt -y upgrade

# Useful tools
sudo apt -y install git curl jq python3-venv python3-pip build-essential     ffmpeg alsa-utils libasound2t64 libasound2-dev libportaudio2
```

### (Optional) Headless audio sanity
```bash
# See devices (after everything is up)
aplay -l
cat /proc/asound/cards
```

---

## 2) NVIDIA driver (GPU acceleration)

```bash
# Let Ubuntu choose the correct proprietary driver
sudo ubuntu-drivers autoinstall

# Reboot to load the driver
sudo reboot
```

After reboot:
```bash
nvidia-smi
# Expect a table with your GPU and a CUDA version.
```

---

## 3) Project layout

```text
$HOME/
  ├─ .venv/                       # Python virtualenv
  ├─ Style-Bert-VITS2-API/        # Repo
  │   ├─ server_fastapi.py        # (custom version with save/play flags)
  │   ├─ config/…
  │   └─ model_assets/
  │        └─ Portal_GLaDOS_v1/   # <== you provide this folder (config.json, *.safetensors, style_vectors.npy)
  ├─ start_tts_server.sh
  ├─ tts_restart.sh
  └─ (systemd unit) /etc/systemd/system/stylebert.service
```

> **Note:** We don’t redistribute model files. Copy your `Portal_GLaDOS_v1` folder back under
`Style-Bert-VITS2-API/model_assets/` exactly as before.

---

## 4) Create venv + install Python deps

```bash
cd ~
python3 -m venv .venv
source ~/.venv/bin/activate

# Upgrade basics
pip install --upgrade pip wheel setuptools

# PyTorch with CUDA (12.1 wheels work with the driver we used)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

# Core deps for the project (examples; the repo’s requirements cover the rest)
pip install sounddevice scipy fastapi uvicorn GPUtil psutil
```

Quick GPU check in this venv:
```bash
python - <<'PY'
import torch
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
PY
```

---

## 5) Get the repo and model assets

```bash
cd ~
git clone https://github.com/svc-develop-team/Style-Bert-VITS2-API.git  # or your fork
cd Style-Bert-VITS2-API

# Place your model assets here
#   model_assets/Portal_GLaDOS_v1/config.json
#   model_assets/Portal_GLaDOS_v1/*.safetensors
#   model_assets/Portal_GLaDOS_v1/style_vectors.npy
```

---

## 6) Configure the server port (8000)

Edit `config/config.yml` (or `config.yml`) and set:
```yaml
server:
  port: 8000
  device: "cuda"   # or "cpu" if needed
  language: "EN"
  limit: 300
  origins:
    - "*"
```

> The device is auto-detected inside `server_fastapi.py`, but the rest of the system still
expects `cuda` here by default.

---

## 7) Use the **custom server_fastapi.py** (save/play flags)

Replace the repo’s `server_fastapi.py` with the one included in this package:
`server_fastapi.py` (see file in this download bundle). It adds two query flags:
- `save_audio=true|false` — save the WAV under `~/Style-Bert-VITS2-API/saved_audio/`
- `play_locally=true|false` — play the synthesized result on the server via ALSA

---

## 8) Test run (manual)

```bash
# Start the API once (foreground)
cd ~/Style-Bert-VITS2-API
source ~/.venv/bin/activate
python server_fastapi.py
# You should see it listening on 0.0.0.0:8000
```

In a second shell:
```bash
# Check model styles/speakers
curl -s http://localhost:8000/models/info | jq

# Synthesize (GLaDOS model, neutral style)
curl -X POST "http://localhost:8000/voice" -G   --data-urlencode "text=GLaDOS service online."   --data-urlencode "model_id=0"   --data-urlencode "speaker_name=Portal_GLaDOS_v1"   --data-urlencode "style=Neutral"   --data-urlencode "save_audio=true"   --data-urlencode "play_locally=true"   --output test.wav
```

If `play_locally=true` produces no sound:
- Ensure speakers are on the correct analog jack and not muted (`alsamixer`).
- Verify audio devices:
  ```bash
  aplay -l
  cat /proc/asound/cards
  ```
- Make sure your user is in the **audio** group and log back in:
  ```bash
  sudo usermod -aG audio $USER
  exec su -l $USER
  ```

---

## 9) Systemd service (auto-start)

Install the two scripts in your home directory:
- `~/start_tts_server.sh` — activates venv and launches API
- `~/tts_restart.sh` — helper to restart/reload the service during dev

Install the unit:
`/etc/systemd/system/stylebert.service`

Then enable:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now stylebert.service
systemctl status stylebert.service
journalctl -fu stylebert.service
```

---

## 10) Common issues & fixes

**A. Unplayable WAV from curl**
- Ensure you saved the response with `--output file.wav`
- Confirm the server returned `audio/wav` (curl without `--output` spams binary to the terminal)

**B. “speaker_name not found”**
- Query models: `curl http://localhost:8000/models/info | jq`
- Use a valid `speaker_name` and `style` from that output

**C. No audio devices (aplay shows none)**
- Reinitialize ALSA:
  ```bash
  sudo mv /var/lib/alsa/asound.state /var/lib/alsa/asound.state.bak 2>/dev/null
  sudo alsactl init
  ```
- Reload HDA driver:
  ```bash
  sudo modprobe -r snd_hda_intel
  sudo modprobe snd_hda_intel
  ```
- Ensure membership in `audio` group and re-login.

**D. FastAPI on wrong port**
- Check the `server:` section in `config.yml` (we use **8000**).

**E. GPU not used**
- `python - <<'PY' ...` check above
- Confirm `nvidia-smi` shows the driver. Reinstall driver via `ubuntu-drivers autoinstall` if needed.

---

## 11) Useful endpoints

- `GET /models/info` — report model, speakers, styles
- `POST /voice` — synthesis (query flags documented above)
- `GET /tools/get_audio?path=/full/path.wav` — stream a saved WAV

---

## 12) Backup list (copy these between machines)

- `~/Style-Bert-VITS2-API/model_assets/Portal_GLaDOS_v1/` (model)
- `~/Style-Bert-VITS2-API/server_fastapi.py` (custom)
- `~/start_tts_server.sh`, `~/tts_restart.sh`
- `/etc/systemd/system/stylebert.service` (unit file)
- Optionally: `~/Style-Bert-VITS2-API/saved_audio/`

---

## 13) One-liner reinstall (automates most steps)

Use the included `bootstrap_stylebert_tts.sh` (see below). It will:
- install packages and drivers
- set up the Python venv
- clone/update the repo
- drop in the custom files (server, scripts, unit)
- enable and start the service

> You still **must** copy your **model_assets/Portal_GLaDOS_v1** folder afterwards.

---

## Appendix: curl examples

```bash
# Basic GPU-accelerated (local playback off)
curl -X POST "http://localhost:8000/voice" -G   --data-urlencode "text=Hello from GLaDOS."   --data-urlencode "model_id=0"   --data-urlencode "speaker_name=Portal_GLaDOS_v1"   --data-urlencode "style=Neutral"   --data-urlencode "save_audio=false"   --data-urlencode "play_locally=false"   --output output.wav

# Local playback only (no save)
curl -X POST "http://localhost:8000/voice" -G   --data-urlencode "text=Playing from the Linux host."   --data-urlencode "model_id=0"   --data-urlencode "speaker_name=Portal_GLaDOS_v1"   --data-urlencode "style=Neutral"   --data-urlencode "play_locally=true"   --output /dev/null

# Save-only (no local playback)
curl -X POST "http://localhost:8000/voice" -G   --data-urlencode "text=Cache this line for later."   --data-urlencode "model_id=0"   --data-urlencode "speaker_name=Portal_GLaDOS_v1"   --data-urlencode "style=Neutral"   --data-urlencode "save_audio=true"   --output /dev/null
```
