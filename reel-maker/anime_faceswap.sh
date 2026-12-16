#!/bin/bash
# Cartoon/anime reel: put MAN and WOMAN faces on the cartoon characters, kept in anime style.
# Usage: bash anime_faceswap.sh REEL OUT.mp4 "MAN1.jpg MAN2.jpg" "WOMAN1.jpg WOMAN2.jpg"
set -e
REEL=$(realpath "$1"); OUT=$(realpath -m "$2"); MAN=$(realpath $3); WOMAN=$(realpath $4)
HERE=$(dirname $(realpath $0)); T=$(mktemp -d)
[ -d /opt/animegan/animegan2-pytorch ] || git clone -q --depth 1 https://github.com/bryandlee/animegan2-pytorch.git /opt/animegan/animegan2-pytorch
C="--processors face_swapper --face-swapper-model hyperswap_1a_256 --face-swapper-pixel-boost 512x512 --face-selector-mode many \
 --face-mask-types box occlusion --face-mask-blur 0.4 --face-detector-score 0.3 --execution-providers cpu \
 --execution-thread-count $(nproc) --output-video-quality 95 --log-level error"
FPS=$(ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of csv=p=0 "$REEL")
cd /opt/facefusion
python3 facefusion.py headless-run -s $MAN -t "$REEL" -o $T/m.mp4 --face-selector-gender male $C
python3 facefusion.py headless-run -s $WOMAN -t $T/m.mp4 -o $T/sw.mp4 --face-selector-gender female $C
mkdir $T/fr; ffmpeg -loglevel error -i $T/sw.mp4 -q:v 1 $T/fr/%05d.png
python3 $HERE/anime_faces.py $T/fr
ffmpeg -y -loglevel error -framerate $FPS -i $T/fr/%05d.png -i "$REEL" -map 0:v -map 1:a -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a copy -shortest "$OUT"
rm -rf $T; echo "Done: $OUT"
