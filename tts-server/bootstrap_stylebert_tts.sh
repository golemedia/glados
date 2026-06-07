#!/usr/bin/env bash
# Bootstrap a fresh Ubuntu Server into a working Style-Bert-VITS2 TTS host.
# Usage:  curl -fsSL <this-file-url> | bash
set -euo pipefail

USER_HOME="$HOME"
REPO_DIR="$USER_HOME/Style-Bert-VITS2-API"
VENV="$USER_HOME/.venv"

echo "==> Updating OS and installing base packages"
sudo apt update
sudo apt -y upgrade
sudo apt -y install git curl jq python3-venv python3-pip build-essential \
  ffmpeg alsa-utils libasound2t64 libasound2-dev libportaudio2

echo "==> Installing NVIDIA driver (autoinstall)"
if command -v ubuntu-drivers >/dev/null 2>&1; then
  sudo ubuntu-drivers autoinstall || true
else
  echo "ubuntu-drivers not found; skipping driver autoinstall."
fi

echo "==> Creating Python venv"
python3 -m venv "$VENV"
source "$VENV/bin/activate"
pip install --upgrade pip wheel setuptools

echo "==> Installing PyTorch (CUDA 12.1 wheels)"
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

echo "==> Installing Python deps"
pip install sounddevice scipy fastapi uvicorn GPUtil psutil

echo "==> Cloning or updating repo"
if [ -d "$REPO_DIR/.git" ]; then
  git -C "$REPO_DIR" pull --ff-only
else
  git clone https://github.com/svc-develop-team/Style-Bert-VITS2-API.git "$REPO_DIR"
fi

echo "==> Dropping in custom server and helper scripts"
cat > "$USER_HOME/start_tts_server.sh" <<'EOS'
#!/usr/bin/env bash
set -euo pipefail

cd "$HOME/Style-Bert-VITS2-API"
source "$HOME/.venv/bin/activate"

# Launch FastAPI on configured port
exec python server_fastapi.py

EOS
chmod +x "$USER_HOME/start_tts_server.sh"

cat > "$USER_HOME/tts_restart.sh" <<'EOS'
#!/usr/bin/env bash
set -euo pipefail
echo "Restarting Style-Bert TTS service..."
sudo systemctl daemon-reload
sudo systemctl restart stylebert.service
sleep 1
echo "Fetching service status..."
systemctl --no-pager --lines=20 status stylebert.service || true

EOS
chmod +x "$USER_HOME/tts_restart.sh"

cat > "$REPO_DIR/server_fastapi.py" <<'EOS'
"""
API server for TTS
"""

import argparse
import os
import sys
from io import BytesIO
from pathlib import Path
from typing import Any, Optional
from urllib.parse import unquote

import GPUtil
import psutil
import uvicorn
import torch

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from scipy.io import wavfile

from config import config
from style_bert_vits2.constants import (
    DEFAULT_ASSIST_TEXT_WEIGHT,
    DEFAULT_LENGTH,
    DEFAULT_LINE_SPLIT,
    DEFAULT_NOISE,
    DEFAULT_NOISEW,
    DEFAULT_SDP_RATIO,
    DEFAULT_SPLIT_INTERVAL,
    DEFAULT_STYLE,
    DEFAULT_STYLE_WEIGHT,
    Languages,
)
from style_bert_vits2.logging import logger
from style_bert_vits2.nlp import bert_models
from style_bert_vits2.nlp.japanese import pyopenjtalk_worker as pyopenjtalk
from style_bert_vits2.nlp.japanese.user_dict import update_dict
from style_bert_vits2.tts_model import TTSModel, TTSModelHolder

ln = config.server_config.language

# CUDA banner
if torch.cuda.is_available():
    print("✅ CUDA available. Using GPU:", torch.cuda.get_device_name(0))
else:
    print("⚠️ CUDA not available. Using CPU.")

# Start pyopenjtalk worker
pyopenjtalk.initialize_worker()
update_dict()

# Preload BERTs
for lang in [Languages.JP, Languages.EN, Languages.ZH]:
    bert_models.load_model(lang)
    bert_models.load_tokenizer(lang)


def raise_validation_error(msg: str, param: str):
    logger.warning(f"Validation error: {msg}")
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=[dict(type="invalid_params", msg=msg, loc=["query", param])],
    )


class AudioResponse(Response):
    media_type = "audio/wav"


loaded_models: list[TTSModel] = []


def load_models(model_holder: TTSModelHolder):
    global loaded_models
    loaded_models = []
    for model_name, model_paths in model_holder.model_files_dict.items():
        model = TTSModel(
            model_path=model_paths[0],
            config_path=model_holder.root_dir / model_name / "config.json",
            style_vec_path=model_holder.root_dir / model_name / "style_vectors.npy",
            device=model_holder.device,
        )
        loaded_models.append(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true", help="Use CPU instead of GPU")
    parser.add_argument("--dir", "-d", type=str, help="Model directory", default=config.assets_root)
    args = parser.parse_args()

    device = "cpu" if args.cpu else ("cuda" if torch.cuda.is_available() else "cpu")

    model_dir = Path(args.dir)
    model_holder = TTSModelHolder(model_dir, device)
    if len(model_holder.model_names) == 0:
        logger.error(f"Models not found in {model_dir}.")
        sys.exit(1)

    logger.info("Loading models...")
    load_models(model_holder)

    limit = config.server_config.limit
    app = FastAPI()
    allow_origins = config.server_config.origins
    if allow_origins:
        logger.warning(f"CORS allow_origins={config.server_config.origins}. If you don't want, modify config.yml")
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.server_config.origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.api_route("/voice", methods=["GET", "POST"], response_class=AudioResponse)
    async def voice(
        request: Request,
        text: str = Query(..., min_length=1, max_length=limit),
        encoding: str = Query(None),
        model_id: int = Query(0),
        speaker_name: str = Query(None),
        speaker_id: int = Query(0),
        sdp_ratio: float = Query(DEFAULT_SDP_RATIO),
        noise: float = Query(DEFAULT_NOISE),
        noisew: float = Query(DEFAULT_NOISEW),
        length: float = Query(DEFAULT_LENGTH),
        language: Languages = Query(ln),
        auto_split: bool = Query(DEFAULT_LINE_SPLIT),
        split_interval: float = Query(DEFAULT_SPLIT_INTERVAL),
        assist_text: Optional[str] = Query(None),
        assist_text_weight: float = Query(DEFAULT_ASSIST_TEXT_WEIGHT),
        style: Optional[str] = Query(DEFAULT_STYLE),
        style_weight: float = Query(DEFAULT_STYLE_WEIGHT),
        reference_audio_path: Optional[str] = Query(None),
        save_audio: bool = Query(False),
        play_locally: bool = Query(False),
    ):
        logger.info(f"{request.client.host}:{request.client.port}/voice  { unquote(str(request.query_params)) }")

        if model_id >= len(model_holder.model_names):
            raise_validation_error(f"model_id={model_id} not found", "model_id")

        model = loaded_models[model_id]

        if speaker_name:
            if speaker_name not in model.spk2id:
                raise_validation_error(f"speaker_name={speaker_name} not found", "speaker_name")
            speaker_id = model.spk2id[speaker_name]
        elif speaker_id not in model.id2spk:
            raise_validation_error(f"speaker_id={speaker_id} not found", "speaker_id")

        if style not in model.style2id:
            raise_validation_error(f"style={style} not found", "style")

        if encoding:
            text = unquote(text, encoding=encoding)

        sr, audio = model.infer(
            text=text,
            language=language,
            speaker_id=speaker_id,
            reference_audio_path=reference_audio_path,
            sdp_ratio=sdp_ratio,
            noise=noise,
            noise_w=noisew,
            length=length,
            line_split=auto_split,
            split_interval=split_interval,
            assist_text=assist_text,
            assist_text_weight=assist_text_weight,
            use_assist_text=bool(assist_text),
            style=style,
            style_weight=style_weight,
        )

        if save_audio:
            save_dir = Path("saved_audio")
            save_dir.mkdir(exist_ok=True)
            filename = f"{speaker_id}_{language}_{style}_{hash(text)}.wav"
            save_path = save_dir / filename
            wavfile.write(save_path, sr, audio)
            logger.info(f"Saved audio to {save_path}")

        if play_locally:
            try:
                import sounddevice as sd
                import numpy as np
                logger.info("Playing audio locally...")
                sd.play(np.asarray(audio, dtype=np.float32), samplerate=sr)
                sd.wait()
            except Exception as e:
                logger.warning(f"Local playback failed: {e}")

        with BytesIO() as wavContent:
            wavfile.write(wavContent, sr, audio)
            return Response(content=wavContent.getvalue(), media_type="audio/wav")

    @app.get("/models/info")
    def get_loaded_models_info():
        result: dict[str, dict[str, Any]] = dict()
        for model_id, model in enumerate(loaded_models):
            result[str(model_id)] = {
                "config_path": model.config_path,
                "model_path": model.model_path,
                "device": model.device,
                "spk2id": model.spk2id,
                "id2spk": model.id2spk,
                "style2id": model.style2id,
            }
        return result

    @app.post("/models/refresh")
    def refresh():
        model_holder.refresh()
        load_models(model_holder)
        return get_loaded_models_info()

    @app.get("/status")
    def get_status():
        cpu_percent = psutil.cpu_percent(interval=1)
        memory_info = psutil.virtual_memory()
        gpuInfo = []
        devices = ["cpu"] + [f"cuda:{i}" for i in range(torch.cuda.device_count())]
        gpus = GPUtil.getGPUs()
        for gpu in gpus:
            gpuInfo.append(
                {
                    "gpu_id": gpu.id,
                    "gpu_load": gpu.load,
                    "gpu_memory": {
                        "total": gpu.memoryTotal,
                        "used": gpu.memoryUsed,
                        "free": gpu.memoryFree,
                    },
                }
            )
        return {
            "devices": devices,
            "cpu_percent": cpu_percent,
            "memory_total": memory_info.total,
            "memory_available": memory_info.available,
            "memory_used": memory_info.used,
            "memory_percent": memory_info.percent,
            "gpu": gpuInfo,
        }

    @app.get("/tools/get_audio", response_class=AudioResponse)
    def get_audio(request: Request, path: str = Query(..., description="local wav path")):
        logger.info(f"{request.client.host}:{request.client.port}/tools/get_audio  { unquote(str(request.query_params)) }")
        if not os.path.isfile(path):
            raise_validation_error(f"path={path} not found", "path")
        if not path.lower().endswith(".wav"):
            raise_validation_error(f"wav file not found in {path}", "path")
        return FileResponse(path=path, media_type="audio/wav")

    logger.info(f"server listen: http://127.0.0.1:{config.server_config.port}")
    logger.info(f"API docs: http://127.0.0.1:{config.server_config.port}/docs")
    uvicorn.run(app, port=config.server_config.port, host="0.0.0.0", log_level="warning")

EOS

echo "==> Installing systemd unit"
UNIT_FILE="/etc/systemd/system/stylebert.service"
TMP_UNIT="$(mktemp)"
cat > "$TMP_UNIT" <<'EOS'
[Unit]
Description=Style-Bert-VITS2 TTS Server
After=network.target sound.target

[Service]
Type=simple
User=%i
WorkingDirectory=%h/Style-Bert-VITS2-API
ExecStart=%h/start_tts_server.sh
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target

EOS
sudo mv "$TMP_UNIT" "$UNIT_FILE"
sudo chown root:root "$UNIT_FILE"
sudo chmod 0644 "$UNIT_FILE"

echo "==> Enabling and starting the service"
sudo systemctl daemon-reload
sudo systemctl enable --now stylebert.service

echo
echo "==> IMPORTANT: Copy your model assets to:"
echo "    $REPO_DIR/model_assets/Portal_GLaDOS_v1/"
echo "    (config.json, *.safetensors, style_vectors.npy)"
echo
echo "==> Then restart the service:"
echo "    $HOME/tts_restart.sh"
echo
echo "Done."
