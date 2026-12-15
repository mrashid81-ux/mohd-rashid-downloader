# Project instructions

- Use the `caveman` skill (`.claude/skills/caveman`) for every reply in this repository, to save tokens.
- Reply in the user's language (Hindi when the user writes in Hindi). The user is not technical and often uses a phone: give plain steps.
- Privacy first: the user's photos, videos and data stay private. Never upload them to a public place, a public repo,
  or any outside service (AI sites, connectors, file hosts) without asking the user first. Delete inputs when the job is done.
- Free tools first. Suggest a paid tool only as the last option, after saying which free ones were tried.

# Private memory

At the start of every session, attach the private repo `mrashid81-ux/claude-brain` (add_repo) and read its
`MEMORY.md`. Personal details live there, never in this public repo. Update it when something changes.

# Project memory

## Reel work (main use right now)
Goal: the user sends a reference reel (video file) and a photo of themself. Claude studies the reel
(background, on-screen text, cuts, speed, zoom, effects, song), recreates it as is for checking,
then applies the user's photo the same way. Private use only; keep the reel's own audio.

Workflow:
1. Get the reel as a video FILE in chat. Instagram/TikTok links do not work here: those hosts are blocked
   and their video servers change every time.
2. Extract frames with ffmpeg and look at them; detect cuts with `reel-maker/reel_maker.py`
   (PySceneDetect), beats with librosa, on-screen text with tesseract (eng + hin), speech with faster-whisper.
3. Write the breakdown for the user, rebuild the reel, send it with SendUserFile.
4. Put the user's photo in: rembg removes the photo background; LivePortrait (`/opt/liveportrait`)
   copies face and head movement from the reel onto the photo
   (`python3 inference.py -s PHOTO -d DRIVING.mp4 --flag-force-cpu`; about 1 minute per second of video on CPU).
5. Full-body dance needs a GPU. Free route: the user's own free Kaggle account (about 30 GPU hours a week)
   running Wan2.2-Animate or MimicMotion. Not set up yet: the user must make the account
   and verify a phone number first; the API token goes only in the credential card, never in chat.

Reels made of ONE still photo with moving lyric words: use `reel-maker/overlay_transfer.py`
(it lifts the moving words/glow off the reel and lays them on the user's photo). Keep any kept strip
narrow so the old person in the reel never shows on the user's photo.

Reels from film scenes with a man and a woman: BEST is `bash reel-maker/faceswap_pro.sh REEL OUT "MAN photos" "WOMAN photos"`
(FaceFusion, hyperswap 256 + occlusion mask + GFPGAN; about 3 min per second of video on CPU). Fallback: `reel-maker/faceswap.py --man A.jpg [A2.jpg] --woman B.jpg [B2.jpg]`
(InsightFace inswapper, CPU, about 15 s per second of video). Needs clear, front-facing face photos.

Tools are installed by the setup script of the cloud environment "mohd-rashid-downloader" (copy in `reel-maker/setup_env.sh`). Start new sessions on that environment. If a tool is missing, run `bash reel-maker/setup_env.sh`.
Claude cannot name a song from its sound: ask the user for the song name shown under the reel.

## Repository state
- `main` holds the original downloader site (app.py, Dockerfile, Caddyfile, setup.sh, cloud-init.yaml).
- Reel tools, the caveman skill and this file were added on branch `claude/optimistic-clarke-eca0wb` (PR to `main`).
