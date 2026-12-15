#!/usr/bin/env python3
"""Free reel maker: copy a reference reel's editing style onto your own clips.

It reads the reference video, finds where its cuts happen (scene changes),
and builds a new 9:16 reel (1080x1920) from YOUR photos and video clips,
cutting at exactly the same moments. By default the reference's audio is
reused so the cuts land on the same beats.

Everything is free and runs on your own computer: Python, ffmpeg and
PySceneDetect. No account, no credits.

Usage:
    python reel_maker.py REFERENCE MEDIA_FOLDER [-o out.mp4]
                         [--audio reference|none|FILE] [--threshold 27]

REFERENCE can be a video file or a link (downloaded with yt-dlp).
Only use videos and music you own or have permission to use.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp"}
MIN_SEG = 0.4  # seconds; shorter cuts are merged into the next one


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Command failed: {' '.join(cmd[:4])} ...\n{r.stderr[-1500:]}")
    return r.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def has_audio(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a",
               "-show_entries", "stream=index", "-of", "csv=p=0", str(path)])
    return bool(out.strip())


def fetch_reference(ref, work):
    if Path(ref).exists():
        return Path(ref)
    if not ref.startswith(("http://", "https://")):
        sys.exit(f"Reference not found: {ref}")
    import yt_dlp
    print("Downloading reference video ...")
    opts = {"outtmpl": str(work / "reference.%(ext)s"), "quiet": True,
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4"}
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([ref])
    files = list(work.glob("reference.*"))
    if not files:
        sys.exit("Could not download the reference video.")
    return files[0]


def cut_points(ref, threshold):
    """Return segment lengths (seconds) of the reference, in order."""
    from scenedetect import ContentDetector, detect
    total = duration(ref)
    scenes = detect(str(ref), ContentDetector(threshold=threshold))
    cuts = [getattr(s[0], "seconds", None) or s[0].get_seconds() for s in scenes[1:]]
    if not cuts:  # no hard cuts found: fall back to an even 1.5 s rhythm
        n = max(1, round(total / 1.5))
        cuts = [total * i / n for i in range(1, n)]
    bounds = [0.0] + cuts + [total]
    segs = []
    for a, b in zip(bounds, bounds[1:]):
        length = b - a
        if segs and length < MIN_SEG:
            segs[-1] += length
        else:
            segs.append(length)
    if len(segs) > 1 and segs[0] < MIN_SEG:
        segs[1] += segs.pop(0)
    return segs, total


def list_media(folder):
    files = sorted(p for p in Path(folder).iterdir()
                   if p.suffix.lower() in IMAGE_EXT | VIDEO_EXT)
    if not files:
        sys.exit(f"No photos or videos found in {folder}")
    return files


FIT = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
       f"crop={W}:{H},setsar=1,fps={FPS},format=yuv420p")


def render_segment(src, length, out, offset):
    if src.suffix.lower() in IMAGE_EXT:
        frames = max(1, round(length * FPS))
        # gentle zoom-in (Ken Burns) so photos do not look frozen
        vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,"
              f"crop={W*2}:{H*2},"
              f"zoompan=z='min(1+0.0015*on,1.15)':d={frames}"
              f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},"
              "setsar=1,format=yuv420p")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(src),
               "-vf", vf, "-frames:v", str(frames)]
    else:
        src_len = duration(src)
        start = offset % max(src_len - length, 0.001) if src_len > length else 0
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}",
               "-stream_loop", "-1", "-i", str(src), "-t", f"{length:.3f}",
               "-vf", FIT, "-an"]
    run(cmd + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-r", str(FPS), str(out)])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference", help="reference reel: file or link")
    ap.add_argument("media", help="folder with your photos and video clips")
    ap.add_argument("-o", "--output", default="my_reel.mp4")
    ap.add_argument("--audio", default="reference",
                    help="'reference' (default), 'none', or a music file")
    ap.add_argument("--threshold", type=float, default=27.0,
                    help="cut sensitivity; lower finds more cuts (default 27)")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is not installed. See README.md.")

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        ref = fetch_reference(args.reference, work)
        segs, total = cut_points(ref, args.threshold)
        media = list_media(args.media)
        print(f"Reference: {total:.1f}s, {len(segs)} cuts. Your files: {len(media)}")

        parts, used = [], {}
        for i, length in enumerate(segs):
            src = media[i % len(media)]
            offset = used.get(src, 0.0)
            used[src] = offset + length
            part = work / f"part{i:03d}.mp4"
            render_segment(src, length, part, offset)
            parts.append(part)
            print(f"  cut {i+1}/{len(segs)}: {length:.2f}s <- {src.name}")

        listfile = work / "list.txt"
        listfile.write_text("".join(f"file '{p}'\n" for p in parts))
        silent = work / "video.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", str(listfile), "-c", "copy", str(silent)])

        out = Path(args.output).resolve()
        audio = None
        if args.audio == "reference":
            audio = ref if has_audio(ref) else None
        elif args.audio != "none":
            audio = Path(args.audio)
            if not audio.exists():
                sys.exit(f"Audio file not found: {audio}")
        if audio:
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent),
                 "-i", str(audio), "-map", "0:v", "-map", "1:a:0",
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)])
        else:
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent),
                 "-c", "copy", "-movflags", "+faststart", str(out)])
    print(f"Done: {out}")


if __name__ == "__main__":
    main()
