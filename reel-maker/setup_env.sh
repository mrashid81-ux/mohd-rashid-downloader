#!/bin/bash
# Installs every free reel tool. Used as the cloud environment setup script; safe to run again.
set -e
apt-get update -q >/dev/null || true
apt-get install -y -q ffmpeg tesseract-ocr tesseract-ocr-hin >/dev/null
pip install -q scenedetect opencv-python-headless yt-dlp "rembg[cpu]" librosa faster-whisper pytesseract
pip install -q torch torchvision onnxruntime pyyaml imageio lmdb tqdm rich ffmpeg-python onnx scikit-image albumentations matplotlib imageio-ffmpeg tyro pykalman huggingface_hub
[ -d /opt/liveportrait ] || git clone -q --depth 1 https://github.com/KwaiVGI/LivePortrait.git /opt/liveportrait
python3 -c "from huggingface_hub import snapshot_download as s; s('KlingTeam/LivePortrait', local_dir='/opt/liveportrait/pretrained_weights', allow_patterns=['insightface/*','liveportrait/*'])" >/dev/null
python3 -c "from rembg import new_session; new_session('u2net')" >/dev/null
pip install -q insightface
mkdir -p /opt/faceswap && python3 -c "from huggingface_hub import hf_hub_download as d; d('ezioruan/inswapper_128.onnx', 'inswapper_128.onnx', local_dir='/opt/faceswap')" >/dev/null
python3 -c "from huggingface_hub import hf_hub_download as d; d('facefusion/models-3.0.0', 'gfpgan_1.4.onnx', local_dir='/opt/faceswap')" >/dev/null
