#!/bin/bash
# Professional two-person face swap with FaceFusion (free, CPU is fine but slow).
# Usage: bash faceswap_pro.sh REEL OUT.mp4 "MAN1.jpg MAN2.jpg" "WOMAN1.jpg WOMAN2.jpg"
# Pass 1 swaps every man's face, pass 2 every woman's. Hairs, hands and lighting are kept.
set -e
REEL=$(realpath "$1"); OUT=$(realpath -m "$2"); MAN=$(realpath $3); WOMAN=$(realpath $4)
FF=/opt/facefusion
[ -d $FF ] || git clone -q --depth 1 https://github.com/facefusion/facefusion.git $FF
COMMON="--processors face_swapper face_enhancer --face-swapper-model hyperswap_1a_256 \
 --face-swapper-pixel-boost 512x512 --face-enhancer-model gfpgan_1.4 --face-enhancer-blend 60 \
 --face-selector-mode many --face-mask-types box occlusion --face-mask-blur 0.4 \
 --execution-providers cpu --execution-thread-count $(nproc) --output-video-quality 95 --log-level error"
TMP="${OUT%.mp4}.men.mp4"
cd $FF
python3 facefusion.py headless-run -s $MAN -t "$REEL" -o "$TMP" --face-selector-gender male $COMMON
python3 facefusion.py headless-run -s $WOMAN -t "$TMP" -o "$OUT" --face-selector-gender female $COMMON
rm -f "$TMP"
echo "Done: $OUT"
