#!/usr/bin/env bash
# Mohd Rashid's All-in-One Downloader - Oracle Cloud setup
# Run on a fresh Ubuntu 24.04 Oracle VM, from inside this folder:
#   bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"

echo "== Mohd Rashid's All-in-One Downloader setup =="

if [ ! -f .env ]; then
  read -rp "Your domain (example: mohdrashid.duckdns.org): " DOMAIN
  read -rsp "Password for you and your friends: " APP_PASSWORD; echo
  printf 'DOMAIN=%s\nAPP_PASSWORD=%s\n' "$DOMAIN" "$APP_PASSWORD" > .env
  chmod 600 .env
  echo "Saved .env"
fi

# Oracle Ubuntu images block web ports in iptables even after you open
# them in the Oracle console Security List. Open both layers.
echo "Opening firewall ports 80 and 443..."
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT || true
if command -v netfilter-persistent >/dev/null 2>&1; then
  sudo netfilter-persistent save || true
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker..."
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo systemctl enable --now docker

echo "Building and starting your downloader (first time takes a few minutes)..."
sudo docker compose up -d --build

DOMAIN_VALUE="$(grep '^DOMAIN=' .env | cut -d= -f2-)"
echo
echo "Done. Your downloader will be live at: https://${DOMAIN_VALUE}"
echo "HTTPS certificate setup can take 1-2 minutes on first start."
echo "Check status:  sudo docker compose ps"
echo "See logs:      sudo docker compose logs -f"
