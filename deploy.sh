#!/bin/sh
# Deploy headscale-ui on the NAS. Secrets are generated on the NAS and
# written only to ui.env (chmod 600); nothing secret is printed.
set -eu
DOCKER=/usr/local/bin/docker
DIR=/volume1/docker/headscale-ui
cd "$DIR"
mkdir -p data
if [ ! -f ui.env ]; then
  APIKEY=$(sudo -n $DOCKER exec headscale headscale apikeys create -e 365d 2>/dev/null \
    | grep -Eo '[A-Za-z0-9][A-Za-z0-9._-]{19,}' | tail -1)
  if [ -z "$APIKEY" ]; then echo "failed to create headscale api key" >&2; exit 1; fi
  SETUP=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')
  umask 077
  printf 'HEADSCALE_API_KEY=%s\nSETUP_TOKEN=%s\nSERVER_URL=%s\n' \
    "$APIKEY" "$SETUP" "${SERVER_URL:-https://headscale.example.com}" > ui.env
  chmod 600 ui.env
  echo "ui.env created (api key + setup token, not printed)"
else
  echo "ui.env already exists, keeping it"
fi
sudo -n $DOCKER build -t headscale-ui:latest . >/tmp/hsui-build.log 2>&1 || {
  echo "build with python:3.12-alpine failed, retrying with cached python:latest"
  sed -i 's|^FROM .*|FROM python:latest|' Dockerfile
  sudo -n $DOCKER build -t headscale-ui:latest . >>/tmp/hsui-build.log 2>&1
}
sudo -n $DOCKER rm -f headscale-ui >/dev/null 2>&1 || true
sudo -n $DOCKER run -d --name headscale-ui --restart unless-stopped \
  --network headscale-net -p 3031:3000 \
  --env-file "$DIR/ui.env" \
  -e HEADSCALE_URL=http://headscale:8080 \
  -v "$DIR/data:/data" \
  headscale-ui:latest >/dev/null
for i in 1 2 3 4 5 6 7 8 9 10; do
  if curl -sf http://127.0.0.1:3031/healthz >/dev/null 2>&1; then
    echo "headscale-ui up on port 3031"
    exit 0
  fi
  sleep 2
done
echo "container did not become healthy; logs:" >&2
sudo -n $DOCKER logs --tail 30 headscale-ui >&2 || true
exit 1
