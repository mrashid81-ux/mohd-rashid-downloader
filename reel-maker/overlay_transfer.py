#!/usr/bin/env python3
"""Move a reel's moving overlays (lyric words, glow, clouds) onto your own photo.

For reels made of ONE still picture with animated text on top. It works out the
reel's still background (the median of its frames), so anything that moves or
changes (words, smoke, sparkles) is found as the difference from that background.
Those moving parts are laid over your photo, frame by frame, with the reel's own audio.

Usage:
    python overlay_transfer.py REEL PHOTO -o out.mp4
        [--box X Y W H]      where the picture sits in the reel (default: auto, black bars excluded)
        [--keep X0 X1]       a strip of the reel's still background to keep, with a soft fade
                             (e.g. a song card on the left: --keep 0 330)
        [--fog 0.0-1.0]      lay the reel's top haze over your photo at this strength
"""
import argparse
import subprocess
from pathlib import Path

import cv2
import numpy as np


def median_plate(path, samples=90):
    cap = cv2.VideoCapture(str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frames = []
    for i in np.linspace(0, n - 1, min(samples, n)).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = cap.read()
        if ok:
            frames.append(f)
    return np.median(np.stack(frames), axis=0).astype(np.uint8)


def content_box(plate):
    """Find the picture area inside black bars."""
    rows = np.where(plate.mean(axis=(1, 2)) > 12)[0]
    cols = np.where(plate.mean(axis=(0, 2)) > 12)[0]
    return cols[0], rows[0], cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1


def fit(img, w, h):
    s = max(w / img.shape[1], h / img.shape[0])
    r = cv2.resize(img, (round(img.shape[1] * s), round(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    y = (r.shape[0] - h) // 2
    x = (r.shape[1] - w) // 2
    return r[y:y + h, x:x + w]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reel")
    ap.add_argument("photo")
    ap.add_argument("-o", "--output", default="my_reel.mp4")
    ap.add_argument("--box", type=int, nargs=4)
    ap.add_argument("--keep", type=int, nargs=2)
    ap.add_argument("--fog", type=float, default=0.0)
    ap.add_argument("--grade", type=float, default=0.0,
                    help="0-1: match your photo's colours to the reel's mood")
    ap.add_argument("--keep-dim", type=float, default=0.0,
                    help="0-1: darken and grey the kept strip so the old picture under it fades")
    ap.add_argument("--keep-text", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"),
                    help="copy the reel's light text (e.g. the song name) inside this box")
    ap.add_argument("--low", type=float, default=10, help="difference below this is background")
    ap.add_argument("--high", type=float, default=45, help="difference above this is fully overlay")
    args = ap.parse_args()

    plate = median_plate(args.reel)
    H, W = plate.shape[:2]
    x, y, w, h = args.box or content_box(plate)

    base = np.zeros_like(plate)
    photo = cv2.imread(args.photo)
    pic = fit(photo, w, h)
    if args.grade > 0:  # colour transfer in LAB toward the reel's picture
        src = cv2.cvtColor(pic, cv2.COLOR_BGR2LAB).astype(np.float32)
        ref = cv2.cvtColor(plate[y:y + h, x:x + w], cv2.COLOR_BGR2LAB).astype(np.float32)
        moved = (src - src.mean((0, 1))) / (src.std((0, 1)) + 1e-6) * ref.std((0, 1)) + ref.mean((0, 1))
        moved = np.clip(moved, 0, 255)
        mixed = args.grade * moved + (1 - args.grade) * src
        pic = cv2.cvtColor(mixed.astype(np.uint8), cv2.COLOR_LAB2BGR)
    base[y:y + h, x:x + w] = pic
    basef = base.astype(np.float32)
    platef = plate.astype(np.float32)

    if args.keep:  # keep a strip of the reel's still background (song card), soft right edge
        x0, x1 = args.keep
        ramp = np.zeros(W, np.float32)
        ramp[x0:x1] = 1.0
        fade = max(1, (x1 - x0) // 3)
        ramp[x1 - fade:x1] = np.linspace(1, 0, fade)
        m = np.zeros((H, W, 1), np.float32)
        m[y:y + h, :, 0] = ramp
        strip = platef
        if args.keep_dim > 0:
            grey = strip.mean(axis=2, keepdims=True)
            strip = (1 - args.keep_dim) * strip + args.keep_dim * 0.45 * grey
        basef = m * strip + (1 - m) * basef

    if args.keep_text:  # white/grey text of a song card, lifted out of the still background
        x0, y0, x1, y1 = args.keep_text
        box = platef[y0:y1, x0:x1]
        light = box.mean(axis=2)
        spread = box.max(axis=2) - box.min(axis=2)
        t = np.clip((light - 120) / 60, 0, 1) * np.clip((40 - spread) / 20, 0, 1)
        t = cv2.GaussianBlur(t, (0, 0), 0.6)[..., None]
        shade = cv2.GaussianBlur(np.ones_like(t[..., 0]), (0, 0), 1)[..., None] * 0.35
        region = basef[y0:y1, x0:x1] * (1 - shade)  # light shadow so text reads on any photo
        basef[y0:y1, x0:x1] = t * box + (1 - t) * region

    if args.fog > 0:  # the reel's haze, strongest at the top of the picture
        g = np.zeros((H, 1, 1), np.float32)
        g[y:y + h, 0, 0] = np.clip(1 - np.linspace(0, 1, h) / 0.45, 0, 1) * args.fog
        haze = cv2.GaussianBlur(platef, (0, 0), 25)
        basef = g * haze + (1 - g) * basef

    cap = cv2.VideoCapture(str(args.reel))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    tmp = Path(args.output).with_suffix(".silent.mp4")
    out = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    while True:
        ok, f = cap.read()
        if not ok:
            break
        ff = f.astype(np.float32)
        d = np.abs(ff - platef).max(axis=2)
        a = np.clip((d - args.low) / (args.high - args.low), 0, 1)
        a = cv2.GaussianBlur(a, (0, 0), 1.2)[..., None]
        # faint parts (ghost letters, haze) move the photo's own light, not the old sky colour
        soft = np.clip((d - 3) / max(args.low, 1), 0, 1)[..., None]
        shifted = np.clip(basef + soft * (ff - platef), 0, 255)
        out.write((a * ff + (1 - a) * shifted).astype(np.uint8))
    out.release()

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-i", args.reel,
                    "-map", "0:v", "-map", "1:a:0?", "-c:v", "libx264", "-crf", "18",
                    "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy",
                    "-movflags", "+faststart", "-shortest", args.output], check=True)
    tmp.unlink()
    print("Done:", args.output)


if __name__ == "__main__":
    main()
