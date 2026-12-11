#!/usr/bin/env python3
"""Mohd Rashid's All-in-One Downloader - Render edition.

One-file web app (Python standard library + yt-dlp + ffmpeg).
Paste a public video link, pick quality 144p-2160p (4K) or MP3,
watch real percentage progress, then save the file (iPhone: share
sheet -> Save Video -> Photos).

Set APP_PASSWORD in the environment to password-protect the site
(strongly recommended for any public deployment).
Only download content you own or have permission to download.
Private, login-only, members-only or DRM-protected videos cannot
be downloaded.
"""
import json
import os
import re
import secrets
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

PORT = int(os.environ.get("PORT", "10000"))
PASSWORD = os.environ.get("APP_PASSWORD", "").strip()
DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", "/tmp/downloads"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
QUALITIES = ["144", "240", "360", "480", "720", "1080", "1440", "2160", "audio"]
MAX_JOB_AGE = 3600  # seconds; finished files are deleted after this

jobs = {}
jobs_lock = threading.Lock()
active_semaphore = threading.Semaphore(1)  # one download at a time (free tier RAM)
sessions = set()

URL_RE = re.compile(r"https?://[^\s\"'<>]+|(?:www\.)?(?:youtube\.com|youtu\.be|instagram\.com|tiktok\.com|facebook\.com|fb\.watch|x\.com|twitter\.com|vimeo\.com|reddit\.com|dailymotion\.com)/[^\s\"'<>]*", re.I)


def extract_url(text):
    if not text:
        return None
    m = URL_RE.search(str(text).strip())
    if not m:
        return None
    url = m.group(0).rstrip(").,]")
    if not url.startswith("http"):
        url = "https://" + url
    return url


def base_opts():
    return {
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 30,
        "retries": 3,
        "js_runtimes": {"node": {}},
        # Backup player routes: YouTube often refuses the default route
        # with a false age/sign-in error; iOS/TV routes usually work.
        "extractor_args": {"youtube": {"player_client": ["ios", "tv", "web_safari", "web"]}},
    }


def probe(url):
    opts = base_opts()
    opts.update({"skip_download": True})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist" and info.get("entries"):
        info = info["entries"][0]
    heights = sorted({f["height"] for f in info.get("formats", [])
                      if f.get("height") and f.get("vcodec") not in (None, "none")
                      and f["height"] >= 144})
    return {
        "title": info.get("title") or "Video",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration"),
        "heights": heights,
        "thumbnail": info.get("thumbnail"),
    }


def friendly_error(exc):
    msg = str(exc)
    low = msg.lower()
    if "sign in" in low or "age" in low or "login" in low or "private" in low:
        return ("This video needs a signed-in account (private, members-only or "
                "genuinely age-restricted), so it can't be downloaded here. "
                "Try a different public video.")
    if "drm" in low:
        return "This video is DRM-protected and can't be downloaded."
    if "unsupported url" in low:
        return "That link isn't supported. Paste a video link from YouTube, Instagram, TikTok, Facebook, X, Vimeo, Reddit or a direct file link."
    return "Download failed. Check the link and try again, or pick a smaller quality."


def run_download(job_id, url, quality):
    job = jobs[job_id]

    def set_job(**kw):
        with jobs_lock:
            job.update(kw)

    if not active_semaphore.acquire(timeout=600):
        set_job(status="failed", error="Server is busy with another download. Try again in a few minutes.")
        return
    try:
        set_job(status="downloading", progress=5, stage="Connecting…")
        out_tmpl = str(DOWNLOAD_DIR / f"{job_id}.%(ext)s")

        def hook(d):
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                done = d.get("downloaded_bytes") or 0
                if total:
                    pct = 5 + int(87 * min(done / total, 1.0))
                    set_job(progress=pct, stage="Downloading…")
            elif d["status"] == "finished":
                set_job(progress=94, stage="Finishing the file…")

        opts = base_opts()
        opts.update({
            "outtmpl": out_tmpl,
            "progress_hooks": [hook],
            "merge_output_format": "mp4",
        })
        if quality == "audio":
            opts.update({
                "format": "ba/b",
                "postprocessors": [{"key": "FFmpegExtractAudio",
                                    "preferredcodec": "mp3", "preferredquality": "0"}],
            })
        else:
            h = int(quality)
            # Prefer H.264 + AAC in MP4 so iPhone Photos accepts the file;
            # fall back to any codec, then to best available at/below height.
            opts["format"] = (
                f"bv*[height<={h}][vcodec^=avc1]+ba[acodec^=mp4a]/"
                f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"
            )
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
        if info.get("_type") == "playlist" and info.get("entries"):
            info = info["entries"][0]

        files = [p for p in DOWNLOAD_DIR.glob(job_id + ".*")
                 if p.suffix not in (".part", ".ytdl")]
        if not files:
            raise RuntimeError("no output file")
        path = max(files, key=lambda p: p.stat().st_size)
        title = re.sub(r"[\\/:*?\"<>|]", "", info.get("title") or "video")[:80].strip() or "video"
        set_job(
            status="ready", progress=100, stage="Saved — ready to download to your phone",
            file_path=str(path), file_name=f"{title}{path.suffix}",
            size=path.stat().st_size, height=info.get("height"),
            title=info.get("title"), thumbnail=info.get("thumbnail"),
        )
    except Exception as exc:  # noqa: BLE001 - report friendly message to user
        set_job(status="failed", error=friendly_error(exc))
    finally:
        active_semaphore.release()


def cleanup_loop():
    while True:
        time.sleep(300)
        now = time.time()
        with jobs_lock:
            old = [jid for jid, j in jobs.items() if now - j["created"] > MAX_JOB_AGE]
            for jid in old:
                fp = jobs[jid].get("file_path")
                if fp:
                    Path(fp).unlink(missing_ok=True)
                del jobs[jid]


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mohd Rashid's All-in-One Downloader</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,system-ui,Segoe UI,Roboto,sans-serif;background:#0b0b10;color:#f5f1e8}
.wrap{max-width:760px;margin:0 auto;padding:24px 16px 60px}
.badge{display:inline-block;background:#16a34a;color:#fff;font-weight:700;font-size:12px;padding:4px 10px;border-radius:999px;letter-spacing:.08em}
h1{font-size:clamp(28px,6vw,44px);line-height:1.1;margin:14px 0 6px}
h1 .gold{background:linear-gradient(90deg,#f6c453,#ff7a45,#f6c453);background-size:200% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 3s linear infinite}
@keyframes shine{to{background-position:200% 0}}
.sub{color:#b8b2a6;margin:0 0 20px}
.card{background:#15151d;border:1px solid #2a2a36;border-radius:18px;padding:18px;margin:16px 0;animation:rise .5s ease both}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
input[type=text],input[type=password]{width:100%;padding:14px;border-radius:12px;border:1px solid #333344;background:#0f0f16;color:#fff;font-size:16px}
.qgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}
.q{padding:12px 4px;border-radius:12px;border:1px solid #333344;background:#0f0f16;color:#fff;font-weight:700;cursor:pointer}
.q.sel{background:#ff4d2e;border-color:#ff4d2e}
.q.wide{grid-column:1/-1}
.row{display:flex;gap:10px;flex-wrap:wrap}
button.act{flex:1;min-width:140px;padding:15px;border:0;border-radius:14px;font-size:16px;font-weight:800;cursor:pointer}
#checkBtn{background:#23232f;color:#fff}
#dlBtn{background:linear-gradient(90deg,#ff4d2e,#ff7a45);color:#fff}
.bar{height:14px;background:#23232f;border-radius:999px;overflow:hidden;margin:10px 0}
.fill{height:100%;width:0;background:linear-gradient(90deg,#f6c453,#ff4d2e);transition:width .4s ease}
.big{font-size:44px;font-weight:900}
.err{color:#ff8a75}.ok{color:#4ade80}.muted{color:#b8b2a6;font-size:14px}
img.thumb{width:100%;border-radius:12px;margin:10px 0}
a.save{display:block;text-align:center;background:#16a34a;color:#fff;font-weight:800;padding:16px;border-radius:14px;text-decoration:none;margin-top:12px}
.marquee{overflow:hidden;white-space:nowrap;color:#8a8578;font-weight:700;letter-spacing:.06em}
.marquee span{display:inline-block;padding-right:32px;animation:scroll 18s linear infinite}
@keyframes scroll{to{transform:translateX(-100%)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head><body><div class="wrap">
<span class="badge">● LIVE &amp; PUBLIC</span>
<h1><span class="gold">Mohd Rashid's</span><br>All-in-One Downloader</h1>
<p class="sub">Paste a link. Pick quality up to 4K. Download. Save to Photos.</p>
<div class="marquee"><span>YOUTUBE • INSTAGRAM • TIKTOK • FACEBOOK • X • VIMEO • REDDIT • DAILYMOTION • MP3 • 4K •&nbsp;</span><span>YOUTUBE • INSTAGRAM • TIKTOK • FACEBOOK • X • VIMEO • REDDIT • DAILYMOTION • MP3 • 4K •&nbsp;</span></div>

<div class="card" id="loginCard" style="display:none">
  <h3>Enter password</h3>
  <input type="password" id="pw" placeholder="Password">
  <div class="row" style="margin-top:10px"><button class="act" id="loginBtn" style="background:#ff4d2e;color:#fff">Unlock</button></div>
  <p class="err" id="loginErr"></p>
</div>

<div class="card" id="toolCard">
  <input type="text" id="url" placeholder="https://youtube.com/watch?v=…  (paste link or whole share text)">
  <div class="qgrid" id="qgrid"></div>
  <div class="row">
    <button class="act" id="checkBtn">Check link</button>
    <button class="act" id="dlBtn">Download in 1080p</button>
  </div>
  <p class="muted">If the video doesn't have the quality you pick, you get the best one it does have. Big 4K files take longer.</p>
  <div id="probe"></div>
  <div id="job"></div>
</div>

<div class="card">
  <h3>Save to Photos (iPhone)</h3>
  <p class="muted">When the download reaches 100%, tap <b>Save video</b>, then in the share sheet tap <b>Save Video</b> — the video lands in Photos. If you don't see Save Video, tap <b>Save to Files</b> instead.</p>
  <h3>Please note</h3>
  <p class="muted">Only download content you own or have permission to download. Private, login-only, members-only or DRM-protected videos cannot be downloaded.</p>
</div>
<p class="muted" style="text-align:center">Mohd Rashid's All-in-One Downloader</p>
</div>
<script>
const $=id=>document.getElementById(id);
let quality="1080", pollTimer=null;
const QUALS=["144","240","360","480","720","1080","1440","2160"];
function label(q){return q==="2160"?"2160p 4K":q==="audio"?"MP3 audio only":q+"p"}
QUALS.forEach(q=>{const b=document.createElement("button");b.className="q"+(q===quality?" sel":"");b.textContent=label(q);b.onclick=()=>{quality=q;document.querySelectorAll(".q").forEach(x=>x.classList.remove("sel"));b.classList.add("sel");$("dlBtn").textContent="Download in "+label(q)};$("qgrid").appendChild(b)});
const ab=document.createElement("button");ab.className="q wide";ab.textContent="MP3 audio only";ab.onclick=()=>{quality="audio";document.querySelectorAll(".q").forEach(x=>x.classList.remove("sel"));ab.classList.add("sel");$("dlBtn").textContent="Download MP3"};$("qgrid").appendChild(ab);

async function api(path,body){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body||{})});
  if(r.status===401){$("loginCard").style.display="block";throw new Error("Password needed")}
  const data=await r.json().catch(()=>({}));
  if(!r.ok)throw new Error(data.error||"Something went wrong");
  return data;
}
$("loginBtn").onclick=async()=>{try{await api("/api/login",{password:$("pw").value});$("loginCard").style.display="none";$("loginErr").textContent=""}catch(e){$("loginErr").textContent="Wrong password"}};
$("url").addEventListener("paste",()=>setTimeout(()=>{if($("url").value.trim())check()},50));

async function check(){
  const url=$("url").value.trim(); if(!url)return;
  $("probe").innerHTML='<p class="muted">Checking link…</p>';
  try{
    const d=await api("/api/probe",{url});
    const mins=d.duration?Math.floor(d.duration/60)+":"+String(d.duration%60).padStart(2,"0"):"";
    $("probe").innerHTML=(d.thumbnail?'<img class="thumb" src="'+d.thumbnail+'">':"")+
      "<b>"+escapeHtml(d.title)+"</b><p class='muted'>"+escapeHtml(d.uploader||"")+(mins?" • "+mins:"")+
      "<br>Available: "+(d.heights.length?d.heights.map(h=>h+"p").join(", "):"audio")+"</p>";
  }catch(e){$("probe").innerHTML='<p class="err">'+escapeHtml(e.message)+"</p>"}
}
$("checkBtn").onclick=check;

$("dlBtn").onclick=async()=>{
  const url=$("url").value.trim();
  if(!url){$("job").innerHTML='<p class="err">Paste a link first.</p>';return}
  $("job").innerHTML='<p class="muted">Starting…</p>';
  try{
    const d=await api("/api/download",{url,quality});
    poll(d.id);
  }catch(e){$("job").innerHTML='<p class="err">'+escapeHtml(e.message)+"</p>"}
};
function poll(id){
  clearInterval(pollTimer);
  const tick=async()=>{
    try{
      const r=await fetch("/api/jobs/"+id); const j=await r.json();
      if(j.status==="ready"){
        clearInterval(pollTimer);
        $("job").innerHTML='<div class="big ok">100%</div><p class="ok">Saved — ready.</p>'+
          (j.thumbnail?'<img class="thumb" src="'+j.thumbnail+'">':"")+
          "<b>"+escapeHtml(j.title||j.file_name||"Video")+"</b>"+
          '<p class="muted">'+(j.height?j.height+"p • ":"")+fmtSize(j.size)+'</p>'+
          '<a class="save" href="/api/jobs/'+id+'/file">Save video</a>'+
          '<p class="muted">iPhone: tap Save video → share sheet → Save Video → Photos.</p>';
      }else if(j.status==="failed"){
        clearInterval(pollTimer);
        $("job").innerHTML='<p class="err">'+escapeHtml(j.error||"Download failed")+"</p>";
      }else{
        $("job").innerHTML='<div class="big">'+(j.progress||0)+'%</div>'+
          '<div class="bar"><div class="fill" style="width:'+(j.progress||0)+'%"></div></div>'+
          '<p class="muted">'+escapeHtml(j.stage||"Working…")+"</p>";
      }
    }catch(e){/* keep polling */}
  };
  tick(); pollTimer=setInterval(tick,2000);
}
function fmtSize(n){if(!n)return"";return n>1048576?(n/1048576).toFixed(1)+" MB":Math.round(n/1024)+" KB"}
function escapeHtml(s){return String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
fetch("/api/session").then(r=>r.json()).then(d=>{if(d.password_required&&!d.ok)$("loginCard").style.display="block"}).catch(()=>{});
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, code, obj, extra_headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        if not PASSWORD:
            return True
        cookie = self.headers.get("Cookie", "")
        m = re.search(r"session=([A-Za-z0-9_-]+)", cookie)
        return bool(m and m.group(1) in sessions)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 65536:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            return self.send_json(200, {"ok": True})
        if path == "/":
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/session":
            return self.send_json(200, {"password_required": bool(PASSWORD), "ok": self.authed()})
        m = re.match(r"^/api/jobs/([a-f0-9]+)(/file)?$", path)
        if m:
            if not self.authed():
                return self.send_json(401, {"error": "Password needed"})
            job = jobs.get(m.group(1))
            if not job:
                return self.send_json(404, {"error": "Download not found (it may have expired)"})
            if m.group(2):
                return self.serve_file(job)
            return self.send_json(200, {k: job.get(k) for k in
                ("status", "progress", "stage", "error", "title", "thumbnail",
                 "file_name", "size", "height")})
        return self.send_json(404, {"error": "Not found"})

    def serve_file(self, job):
        fp = job.get("file_path")
        if job.get("status") != "ready" or not fp or not Path(fp).exists():
            return self.send_json(404, {"error": "File not ready"})
        path = Path(fp)
        name = job.get("file_name") or path.name
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg" if path.suffix == ".mp3" else "video/mp4")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Content-Disposition",
                         f'attachment; filename="{name.encode("ascii", "ignore").decode() or "video.mp4"}"')
        self.end_headers()
        with open(path, "rb") as f:
            while chunk := f.read(262144):
                self.wfile.write(chunk)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.read_json()
        if path == "/api/login":
            if PASSWORD and secrets.compare_digest(str(data.get("password", "")), PASSWORD):
                token = secrets.token_urlsafe(24)
                sessions.add(token)
                return self.send_json(200, {"ok": True},
                    {"Set-Cookie": f"session={token}; HttpOnly; Path=/; SameSite=Lax; Max-Age=2592000"})
            return self.send_json(401, {"error": "Wrong password"})
        if not self.authed():
            return self.send_json(401, {"error": "Password needed"})
        if path == "/api/probe":
            url = extract_url(data.get("url"))
            if not url:
                return self.send_json(400, {"error": "Paste a valid video link first."})
            try:
                return self.send_json(200, probe(url))
            except Exception as exc:
                return self.send_json(400, {"error": friendly_error(exc)})
        if path == "/api/download":
            url = extract_url(data.get("url"))
            quality = str(data.get("quality", "1080"))
            if not url:
                return self.send_json(400, {"error": "Paste a valid video link first."})
            if quality not in QUALITIES:
                return self.send_json(400, {"error": "Pick a quality from 144p to 2160p, or MP3."})
            job_id = uuid.uuid4().hex[:16]
            with jobs_lock:
                jobs[job_id] = {"status": "queued", "progress": 0, "stage": "Queued…",
                                "created": time.time(), "url": url, "quality": quality}
            threading.Thread(target=run_download, args=(job_id, url, quality), daemon=True).start()
            return self.send_json(200, {"id": job_id})
        return self.send_json(404, {"error": "Not found"})


if __name__ == "__main__":
    threading.Thread(target=cleanup_loop, daemon=True).start()
    print(f"Mohd Rashid's All-in-One Downloader on port {PORT} "
          f"(password {'ON' if PASSWORD else 'OFF - set APP_PASSWORD!'})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
