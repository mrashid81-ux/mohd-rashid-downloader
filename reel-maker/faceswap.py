#!/usr/bin/env python3
"""Put your face (and a partner's) on the two people in a reel. Free, runs on CPU.

1. Finds every face in every frame and sorts them into the reel's two people (by face
   likeness, so a face never jumps to the wrong person between frames).
2. Swaps each person's face with your photo (InsightFace inswapper).
3. Sharpens the new face (GFPGAN 1.4) and matches its colour and light to the scene.
Movement, scenes and the reel's audio stay exactly as they are.

Usage:
    python faceswap.py REEL -o out.mp4 --man me.jpg --woman her.jpg [--enhance 0.75] [--color 0.6]
Needs: insightface, onnxruntime, /opt/faceswap/inswapper_128.onnx and gfpgan_1.4.onnx (setup_env.sh).
Only use faces of people who agreed, and keep results private.
"""
import argparse
import subprocess
from pathlib import Path

import cv2
import insightface
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis

DIR = "/opt/faceswap"
FFHQ = np.array([[0.37691676, 0.46864664], [0.62285697, 0.46912813], [0.50123859, 0.61331904],
                 [0.39308822, 0.72541100], [0.61150205, 0.72490465]], np.float32) * 512


def unit(v):
    return v / (np.linalg.norm(v) + 1e-9)


class Enhancer:
    def __init__(self):
        self.s = ort.InferenceSession(f"{DIR}/gfpgan_1.4.onnx", providers=["CPUExecutionProvider"])
        m = np.zeros((512, 512), np.float32)
        cv2.rectangle(m, (40, 40), (472, 472), 1, -1)
        self.mask = cv2.GaussianBlur(m, (0, 0), 20)

    def __call__(self, frame, kps, strength):
        M = cv2.estimateAffinePartial2D(kps.astype(np.float32), FFHQ, method=cv2.LMEDS)[0]
        crop = cv2.warpAffine(frame, M, (512, 512), borderMode=cv2.BORDER_REPLICATE)
        x = (crop[:, :, ::-1].astype(np.float32) / 255 - 0.5) / 0.5
        y = self.s.run(None, {"input": x.transpose(2, 0, 1)[None]})[0][0]
        y = ((np.clip(y, -1, 1) * 0.5 + 0.5) * 255).transpose(1, 2, 0)[:, :, ::-1]
        y = strength * y + (1 - strength) * crop
        IM = cv2.invertAffineTransform(M)
        h, w = frame.shape[:2]
        back = cv2.warpAffine(y, IM, (w, h), borderMode=cv2.BORDER_REPLICATE)
        mask = cv2.warpAffine(self.mask, IM, (w, h))[..., None]
        return (mask * back + (1 - mask) * frame).clip(0, 255).astype(np.uint8)


def match_color(new, old, bbox, strength):
    """Move the new face's colour and light toward the original face in that spot."""
    h, w = new.shape[:2]
    x0, y0, x1, y1 = bbox.astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return new
    a = cv2.cvtColor(new[y0:y1, x0:x1], cv2.COLOR_BGR2LAB).astype(np.float32)
    b = cv2.cvtColor(old[y0:y1, x0:x1], cv2.COLOR_BGR2LAB).astype(np.float32)
    moved = (a - a.mean((0, 1))) / (a.std((0, 1)) + 1e-6) * b.std((0, 1)) + b.mean((0, 1))
    moved[..., 0] = a[..., 0] - a[..., 0].mean() + (0.5 * a[..., 0].mean() + 0.5 * b[..., 0].mean())
    out = strength * moved + (1 - strength) * a
    m = np.zeros((y1 - y0, x1 - x0), np.float32)
    cv2.ellipse(m, ((x1 - x0) // 2, (y1 - y0) // 2), ((x1 - x0) * 2 // 5, (y1 - y0) * 9 // 20), 0, 0, 360, 1, -1)
    m = cv2.GaussianBlur(m, (0, 0), max(2, (x1 - x0) / 12))[..., None]
    patch = cv2.cvtColor(out.clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
    res = new.copy()
    res[y0:y1, x0:x1] = (m * patch + (1 - m) * new[y0:y1, x0:x1]).astype(np.uint8)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reel")
    ap.add_argument("-o", "--output", default="swapped.mp4")
    ap.add_argument("--man", nargs="+", help="one or more photos of the man")
    ap.add_argument("--woman", nargs="+", help="one or more photos of the woman")
    ap.add_argument("--enhance", type=float, default=0.75, help="0 = off, 1 = full face sharpening")
    ap.add_argument("--color", type=float, default=0.6, help="0 = off, 1 = full colour match to the scene")
    ap.add_argument("--min-size", type=int, default=36, help="skip faces smaller than this many pixels")
    ap.add_argument("--min-sim", type=float, default=0.15, help="skip faces unlike both people")
    args = ap.parse_args()

    app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=-1, det_size=(640, 640))
    swapper = insightface.model_zoo.get_model(f"{DIR}/inswapper_128.onnx", providers=["CPUExecutionProvider"])
    enhance = Enhancer() if args.enhance > 0 else None

    def source(paths):
        """Average the identity of several photos: the new face looks more like the person."""
        found = []
        for path in paths:
            faces = app.get(cv2.imread(path))
            if not faces:
                raise SystemExit(f"No face found in {path}")
            found.append(max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])))
        best = found[0]
        avg = unit(np.mean([unit(f.normed_embedding) for f in found], axis=0))
        best.embedding = avg * np.linalg.norm(best.embedding)
        return best

    src = {"M": source(args.man) if args.man else None, "F": source(args.woman) if args.woman else None}

    # pass 1: find all faces, then sort them into the reel's two people
    cap = cv2.VideoCapture(args.reel)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frames, faces = [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
        faces.append([x for x in app.get(f) if x.bbox[2] - x.bbox[0] >= args.min_size])
    allf = [x for fl in faces for x in fl]
    emb = np.array([unit(x.normed_embedding) for x in allf])
    sex = np.array([x.sex for x in allf])
    cents = [unit(emb[sex == g].mean(0)) if (sex == g).any() else unit(emb.mean(0)) for g in ("M", "F")]
    for _ in range(5):  # k-means with 2 people
        lab = np.argmax(emb @ np.array(cents).T, axis=1)
        cents = [unit(emb[lab == k].mean(0)) if (lab == k).any() else cents[k] for k in (0, 1)]
    who = {}
    for k in (0, 1):
        sx = sex[lab == k]
        who[k] = "M" if (sx == "M").sum() >= (sx == "F").sum() else "F"
    if who[0] == who[1]:
        who = {0: "M", 1: "F"}
    gender_of = {who[0]: 0, who[1]: 1}

    # follow each face through the shot, then give the whole track one person (majority vote),
    # so a turned or smiling face never flips to the other person for a few frames
    def iou(a, b):
        x0, y0 = max(a[0], b[0]), max(a[1], b[1])
        x1, y1 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, x1 - x0) * max(0, y1 - y0)
        return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)

    track_of, tracks, prev = {}, [], []
    for fi, fl in enumerate(faces):
        cur = []
        for face in fl:
            best = max(prev, key=lambda p: iou(p[1].bbox, face.bbox), default=None)
            if best is not None and iou(best[1].bbox, face.bbox) > 0.3 and best[0] not in [c[0] for c in cur]:
                t = best[0]
            else:
                t = len(tracks)
                tracks.append([])
            tracks[t].append(face)
            track_of[id(face)] = t
            cur.append((t, face))
        prev = cur
    track_person = []
    for tr in tracks:
        men = sum(1 for f in tr if f.sex == "M")
        women = len(tr) - men
        if men != women:
            track_person.append(gender_of["M" if men > women else "F"])
        else:
            score = sum(np.array([float(unit(f.normed_embedding) @ c) for c in cents]) for f in tr)
            track_person.append(int(np.argmax(score)))
    print("people:", {who[k]: int((lab == k).sum()) for k in (0, 1)}, "faces,", len(tracks), "tracks", flush=True)
    for t, tr in enumerate(tracks):  # report, so a wrong pick can be spotted
        first = next(i for i, fl in enumerate(faces) if any(id(f) == id(tr[0]) for f in fl))
        print(f"  track {t}: from {first / fps:.1f}s, {len(tr)} frames -> {who[track_person[t]]}", flush=True)

    # pass 2: swap, sharpen, match colour
    tmp = Path(args.output).with_suffix(".silent.mp4")
    h, w = frames[0].shape[:2]
    out = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i, (frame, fl) in enumerate(zip(frames, faces)):
        orig = frame.copy()
        for face in fl:
            k = track_person[track_of[id(face)]]
            if max(float(unit(face.normed_embedding) @ c) for c in cents) < args.min_sim:
                continue
            s = src.get(who[k])
            if s is None:
                continue
            frame = swapper.get(frame, face, s, paste_back=True)
            if enhance:
                frame = enhance(frame, face.kps, args.enhance)
            if args.color > 0:
                frame = match_color(frame, orig, face.bbox, args.color)
        # keep the reel's own white lyric text sharp where it crosses a face
        hsv = cv2.cvtColor(orig, cv2.COLOR_BGR2HSV)
        text = ((hsv[..., 2] > 235) & (hsv[..., 1] < 25)).astype(np.float32)
        text = cv2.GaussianBlur(cv2.dilate(text, np.ones((3, 3), np.uint8)), (0, 0), 0.8)[..., None]
        frame = (text * orig + (1 - text) * frame).astype(np.uint8)
        out.write(frame)
        if (i + 1) % 100 == 0:
            print(f"{i + 1}/{len(frames)} frames", flush=True)
    out.release()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-i", args.reel, "-map", "0:v",
                    "-map", "1:a:0?", "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-movflags", "+faststart", "-shortest", args.output], check=True)
    tmp.unlink()
    print("Done:", args.output)


if __name__ == "__main__":
    main()
