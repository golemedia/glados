#!/usr/bin/env bash
set -euo pipefail
echo "Restarting Style-Bert TTS service..."
sudo systemctl daemon-reload
sudo systemctl restart stylebert.service
sleep 1
echo "Fetching service status..."
systemctl --no-pager --lines=20 status stylebert.service || true
