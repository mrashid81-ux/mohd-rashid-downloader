#!/usr/bin/env python3
"""Put your face (and a partner's) on the people in a reel. Free, runs on CPU.

Every face in every frame is found; men get the --man face, women the --woman face
(InsightFace guesses who is who). Movement, scenes, colours and the reel's audio stay as they are.

Usage:
    python faceswap.py REEL -o out.mp4 --man me.jpg --woman her.jpg
Needs: insightface, onnxruntime, and /opt/faceswap/inswapper_128.onnx (see setup_env.sh).
Only use faces of people who agreed, and keep results private.
"""
import argparse
import subprocess
from pathlib import Path

import cv2
import insightface
from insightface.app import FaceAnalysis

MODEL = "/opt/faceswap/inswapper_128.onnx"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reel")
    ap.add_argument("-o", "--output", default="swapped.mp4")
    ap.add_argument("--man")
    ap.add_argument("--woman")
    ap.add_argument("--min-size", type=int, default=40, help="skip faces smaller than this many pixels")
    args = ap.parse_args()

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))
    swapper = insightface.model_zoo.get_model(MODEL, providers=["CPUExecutionProvider"])

    def source(path):
        faces = app.get(cv2.imread(path))
        if not faces:
            raise SystemExit(f"No face found in {path}")
        return max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))

    src = {"M": source(args.man) if args.man else None, "F": source(args.woman) if args.woman else None}

    cap = cv2.VideoCapture(args.reel)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(3)), int(cap.get(4))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tmp = Path(args.output).with_suffix(".silent.mp4")
    out = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        for face in app.get(frame):
            if face.bbox[2] - face.bbox[0] < args.min_size:
                continue
            s = src.get(face.sex)
            if s is not None:
                frame = swapper.get(frame, face, s, paste_back=True)
        out.write(frame)
        i += 1
        if i % 100 == 0:
            print(f"{i}/{n} frames", flush=True)
    out.release()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-i", args.reel, "-map", "0:v",
                    "-map", "1:a:0?", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", "-shortest", args.output], check=True)
    tmp.unlink()
    print("Done:", args.output)


if __name__ == "__main__":
    main()
