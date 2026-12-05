#!/usr/bin/env bash
# Run after: cloudflared tunnel login
# Usage: ./scripts/setup-tunnel.sh brief.yourdomain.com
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${1:-}"
NAME="morning-brief"
CFDIR="$ROOT/cloudflare"

if [[ -z "$HOST" ]]; then
  echo "Usage: $0 brief.yourdomain.com"
  exit 1
fi
if [[ ! -f "$HOME/.cloudflared/cert.pem" ]] && [[ ! -f "/c/Users/HP/.cloudflared/cert.pem" ]]; then
  echo "No cert.pem. Run: cloudflared tunnel login"
  exit 1
fi

mkdir -p "$CFDIR"
cloudflared tunnel create "$NAME" || true
# Find tunnel id
TID="$(cloudflared tunnel list | awk -v n="$NAME" '$2==n {print $1; exit}')"
if [[ -z "$TID" ]]; then
  echo "Could not find tunnel id for $NAME"
  cloudflared tunnel list
  exit 1
fi

# Credentials land in ~/.cloudflared/<uuid>.json
CREDS=""
for cand in "$HOME/.cloudflared/$TID.json" "/c/Users/HP/.cloudflared/$TID.json"; do
  if [[ -f "$cand" ]]; then CREDS="$cand"; break; fi
done
if [[ -z "$CREDS" ]]; then
  echo "Missing credentials JSON for $TID"
  exit 1
fi
cp "$CREDS" "$CFDIR/$TID.json"

cat > "$CFDIR/config.yml" <<EOF
tunnel: $TID
credentials-file: /etc/cloudflared/$TID.json

ingress:
  - hostname: $HOST
    service: http://feed:8765
  - service: http_status:404
EOF

cloudflared tunnel route dns "$NAME" "$HOST"
echo "Wrote $CFDIR/config.yml"
echo "Next: docker compose up -d --build"
echo "Then set public_base_url: https://$HOST in local.yaml and re-run publish."
