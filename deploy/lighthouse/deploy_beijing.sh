#!/usr/bin/env bash
# Deploy what is on GitHub to easydeal.com.cn (Tencent Lighthouse, Beijing, 82.157.169.23).
# Usage: deploy/lighthouse/deploy_beijing.sh [branch]   (default: main). Push your commits first.
#        deploy/lighthouse/deploy_beijing.sh --rollback   (go back to the image that ran before the last deploy)
#
# The server keeps its own settings in /opt/mamatch (never in Git): .env (database password, demo passcode,
# public URL), Beijing.Caddyfile (easydeal.com.cn + www redirect) and beijing.compose.yaml, which pins the
# web image tag. Each deploy builds a new image tagged easydeal-beijing:<commit>, points
# beijing.compose.yaml at it and keeps the previous file as beijing.compose.previous.yaml for --rollback.
# Old images are kept, so any earlier tag can be put back by hand.
set -Eeuo pipefail

SERVER="${EASYDEAL_SERVER:-root@82.157.169.23}"
REPO_URL="https://github.com/joechangaloha-sys/china-ma-match.git"
MODE="deploy"
BRANCH="${1:-main}"
if [[ "$BRANCH" == "--rollback" ]]; then MODE="rollback"; BRANCH="-"; fi
cd "$(dirname "$0")/../.."

if [[ "$MODE" == "deploy" ]]; then
  if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
    echo "Note: you have uncommitted changes. Only what is pushed to GitHub gets deployed."
  fi
  git fetch --quiet origin "$BRANCH"
  if [[ "$(git rev-parse --abbrev-ref HEAD)" == "$BRANCH" && -n "$(git log --oneline "origin/$BRANCH..HEAD")" ]]; then
    echo "Note: local $BRANCH has commits not on GitHub yet. Run 'git push' first to include them."
  fi
  echo "Deploying origin/$BRANCH ($(git log -1 --format='%h %s' "origin/$BRANCH")) to $SERVER"
else
  echo "Rolling back $SERVER to the image that ran before the last deploy"
fi

ssh -o StrictHostKeyChecking=accept-new "$SERVER" "bash -s -- '$MODE' '$BRANCH' '$REPO_URL'" <<'REMOTE'
set -Eeuo pipefail
MODE="$1"
BRANCH="$2"
REPO_URL="$3"
SRC=/opt/mamatch-src
CONF=/opt/mamatch
ENV_FILE="$CONF/.env"
OVERLAY="$CONF/beijing.compose.yaml"
PREVIOUS="$CONF/beijing.compose.previous.yaml"

for f in "$ENV_FILE" "$OVERLAY" "$CONF/Beijing.Caddyfile"; do
  [[ -f "$f" ]] || { echo "Missing $f. This script only updates an existing Beijing install."; exit 1; }
done

cd "$SRC"
COMPOSE=(docker compose --env-file "$ENV_FILE"
  -f deploy/lighthouse/compose.lighthouse.yaml -f deploy/lighthouse/compose.git.yaml -f "$OVERLAY")

write_overlay() {
  cat > "$OVERLAY.new" <<EOF
services:
  web:
    image: $1
    build:
      args:
        PIP_INDEX_URL: https://mirrors.tencent.com/pypi/simple
  caddy:
    volumes:
      - /opt/mamatch/Beijing.Caddyfile:/etc/caddy/Caddyfile:ro
EOF
  mv "$OVERLAY.new" "$OVERLAY"
}

if [[ "$MODE" == "rollback" ]]; then
  [[ -f "$PREVIOUS" ]] || { echo "No $PREVIOUS: nothing to roll back to."; exit 1; }
  cp "$OVERLAY" "$OVERLAY.rolled-back"
  cp "$PREVIOUS" "$OVERLAY"
  "${COMPOSE[@]}" up -d --no-build web
else
  git remote set-url origin "$REPO_URL"
  git fetch --quiet origin "$BRANCH"
  # Match GitHub exactly; nothing is edited on the server. The branch that ran before stays in the reflog.
  git checkout --quiet -B "$BRANCH" "origin/$BRANCH"
  git reset --quiet --hard "origin/$BRANCH"
  TAG="easydeal-beijing:$(git rev-parse --short=7 HEAD)"
  cp "$OVERLAY" "$PREVIOUS"
  write_overlay "$TAG"
  if ! "${COMPOSE[@]}" build web; then
    cp "$PREVIOUS" "$OVERLAY"
    echo "Build failed; the website was not changed."
    exit 1
  fi
  "${COMPOSE[@]}" up -d web
fi

for attempt in $(seq 1 60); do
  if "${COMPOSE[@]}" exec -T web python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health/ready', timeout=3)" \
    >/dev/null 2>&1; then
    echo "Done: web is running $(grep -oE 'easydeal-beijing:[^ ]+' "$OVERLAY") and reports ready."
    echo "Website: $(grep '^MAMATCH_PUBLIC_URL=' "$ENV_FILE" | cut -d= -f2-)"
    exit 0
  fi
  sleep 5
done
echo "The website did not become ready in time. Recent logs follow."
echo "To go back: deploy/lighthouse/deploy_beijing.sh --rollback"
"${COMPOSE[@]}" logs --tail=80 web
exit 1
REMOTE
