# Mohd Rashid's All-in-One Downloader — Oracle Cloud Always Free package

A public, working downloader website on your own free Oracle server:
paste a link, pick quality 144p–2160p (4K) or MP3, watch real
percentage progress, save the video (iPhone: Save video → share
sheet → Save Video → Photos). Password-locked for you and friends.
Always on — no sleeping like free Render.

Only download content you own or have permission to download.
Private, login-only, members-only or DRM-protected videos cannot
be downloaded.

## What you get free (Oracle Always Free)

- ARM server: 2 CPUs, 12 GB memory, 200 GB disk, 10 TB traffic/month
- No expiry date. A credit/debit card is needed at signup for
  identity verification; Always Free resources are not billed.
- Free ARM servers are sometimes "out of capacity" — retry later,
  or try a smaller size (1 CPU / 6 GB).

## Step 1 — GitHub (free)

1. Create an account: https://github.com/signup
2. New repository: `mohd-rashid-downloader` — make it **Public**
   (needed for the automatic setup; it contains no password).
3. Upload ALL files from this package and Commit.

## Step 2 — Free domain name (DuckDNS, free)

HTTPS needs a domain name pointing at your server.

1. Go to https://www.duckdns.org and sign in (Google/GitHub).
2. Create a subdomain, e.g. `mohdrashid` → `mohdrashid.duckdns.org`.
3. Leave the IP box for now — you will paste your server's public
   IP there in Step 4.

## Step 3 — Oracle Cloud account + server

1. Sign up: https://www.oracle.com/cloud/free/ — choose your
   **home region** carefully (close to you; it cannot be changed).
   Card needed for identity check.
2. In the console: **Compute → Instances → Create instance**.
3. Name: `mohd-rashid-downloader`
4. Image: **Canonical Ubuntu 24.04**
5. Shape: **Ampere VM.Standard.A1.Flex**, set **2 OCPUs / 12 GB**
   (if out of capacity, try 1 OCPU / 6 GB, or retry later).
6. Networking: keep the defaults, **Assign a public IPv4 address** ON.
7. SSH keys: **Generate a key pair** and **download the private key**.
   Keep it safe — do not share it with anyone, including Muse.
8. OPTIONAL automatic setup: **Show advanced options →
   Initialization script**, paste `cloud-init.yaml` after replacing
   `YOUR_GITHUB_USERNAME`, `YOUR_DOMAIN`, `YOUR_PASSWORD`.
   The server then installs everything itself in 5–10 minutes.
9. Create. Wait until the instance is **Running**, copy its
   **Public IP address**.

## Step 4 — Point your domain at the server

On DuckDNS, paste the Public IP into your subdomain's IP box and
tap **update ip**. Wait 2–5 minutes.

## Step 5 — Open web ports in Oracle

1. Instance page → **Subnet** link → **Default Security List**.
2. **Add Ingress Rules** (twice):
   - Source `0.0.0.0/0`, IP Protocol **TCP**, Destination Port **80**
   - Source `0.0.0.0/0`, IP Protocol **TCP**, Destination Port **443**

## Step 6 — If you did NOT use automatic setup, install manually

Use Oracle **Cloud Shell** (icon at top of console) or any terminal:

```bash
ssh -i your-private-key.key ubuntu@YOUR_PUBLIC_IP
git clone https://github.com/YOUR_GITHUB_USERNAME/mohd-rashid-downloader.git
cd mohd-rashid-downloader
bash setup.sh
# type your domain and password when asked
```

## Step 7 — Use and share

Open `https://YOUR_DOMAIN` (example `https://mohdrashid.duckdns.org`),
enter your password, paste a link, download, Save Video to Photos.
Send friends the link + password.

## Good to know

- Oracle may reclaim Always Free servers that stay almost completely
  idle for a long time. Regular use by you/friends avoids this.
- One download runs at a time; others queue. Finished files are
  deleted from the server after 1 hour.
- Update the engine later: SSH in, `cd mohd-rashid-downloader`,
  `git pull`, `sudo docker compose up -d --build`.
  Ask Muse any time for an updated package.
- Never share your SSH private key or server password.

## Files

- `app.py` — website + download engine (yt-dlp + ffmpeg)
- `Dockerfile`, `docker-compose.yml` — app + Caddy (automatic HTTPS)
- `Caddyfile` — HTTPS reverse proxy using your DOMAIN
- `setup.sh` — one-command manual install
- `cloud-init.yaml` — optional fully-automatic install at VM creation
- `.env.example` — domain + password settings template
