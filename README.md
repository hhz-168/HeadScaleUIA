# HeadScaleUIA

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Website](https://img.shields.io/badge/Website-hhz--168.github.io%2FHeadScaleUIA-teal.svg)](https://hhz-168.github.io/HeadScaleUIA/)
[![GitHub](https://img.shields.io/badge/GitHub-hhz--168%2FHeadScaleUIA-black.svg)](https://github.com/hhz-168/HeadScaleUIA)

[繁體中文](README.zh-TW.md) | **English**

A self-made [Headscale](https://headscale.net/) management UI that replaces Headplane: Traditional Chinese / English bilingual interface (follows your browser language, switchable in the UI), dark theme, single-admin password login. The backend is Python standard library only and the frontend is a single HTML file — no external dependencies, no CDN, just one small container to deploy.

![Dashboard](docs/screenshots/dashboard.en.png)

> Screenshots use mock data, not a real tailnet.

## Features

- **Dashboard**: total / online / offline devices, user count, pending routes at a glance, plus recently active devices.
- **Devices**: filter by user; rename, tag, expire, delete; approve or revoke routes (including `0.0.0.0/0` / `::/0` exit nodes).
- **Add device**: two ways — generate a pre-auth key and run a one-line command on the new device, or paste a machine-key registration code/link to approve it.
- **Users**: create, rename and delete users, with per-user device counts.
- **Pre-auth keys**: create (reusable, ephemeral, expiry from 1 hour to custom days), inspect status, copy, revoke, delete.
- **ACL policy**: view and edit the HuJSON policy with format validation before saving (editable in database mode; read-only explanation in file mode).
- **Settings**: change the admin password, view the login server, copy the join command.
- **Bilingual UI**: Traditional Chinese and English; defaults to your browser language, switch anytime on the login screen or in the sidebar, and the choice is remembered.
- **Login protection**: first run sets the admin password with a one-time `SETUP_TOKEN`; the password is stored as a PBKDF2 hash and login/setup attempts are rate-limited.

## Screenshots

### Devices

![Devices](docs/screenshots/devices.en.png)

### Add device (pre-auth key)

![Add device](docs/screenshots/add-device.en.png)

## Architecture

- `server.py`: Python stdlib backend, no external dependencies. Proxies the Headscale REST API (`/api/v1/...`); the Headscale API key stays server-side and never reaches the browser.
- `static/index.html`: single-file frontend, no CDN.
- `Dockerfile`: `python:3.12-alpine`, port 3000 inside the container, `/healthz` health check.
- `deploy.sh`: example Synology NAS deployment script (path, network and port are adjustable).

## Quick start

Prerequisite: a running Headscale whose API key you can obtain (create one on the Headscale host with `headscale apikeys create`), and the UI container must be able to reach the Headscale API (the examples join the same Docker network `headscale-net` and talk to `headscale:8080`).

### Option 1: Docker

```sh
docker build -t headscale-ui .

docker run -d --name headscale-ui --restart unless-stopped \
  --network headscale-net -p 3031:3000 \
  -e HEADSCALE_URL=http://headscale:8080 \
  -e HEADSCALE_API_KEY=<your Headscale API key> \
  -e SETUP_TOKEN=<pick a one-time setup code> \
  -e SERVER_URL=https://headscale.example.com \
  -v "$PWD/data:/data" \
  headscale-ui
```

`SERVER_URL` is the public login-server URL devices use to join (replace `headscale.example.com` with your domain); it appears in the one-line add-device command. Then open `http://<host>:3031` and, on first run, enter the `SETUP_TOKEN` and set the admin password.

### Option 2: NAS example script (deploy.sh)

Sync this directory to the NAS (example path `/volume1/docker/headscale-ui/`, adjustable) and run:

```sh
SERVER_URL=https://headscale.example.com ./deploy.sh
```

Only when `ui.env` does not exist yet, `deploy.sh` creates a fresh Headscale API key and setup token on the NAS and writes them to `ui.env` (chmod 600, never printed); `SERVER_URL` is written into that first `ui.env` too — to change the domain later, edit `ui.env` and recreate the container. The container joins the `headscale-net` network to reach `headscale:8080` and publishes port 3031.

### Forgot the admin password

Delete `data/auth.json`, put a new `SETUP_TOKEN` value in `ui.env`, then run `./deploy.sh` to recreate the container (a plain `docker restart` does not re-read the env file) and set the password again.

## Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `HEADSCALE_URL` | `http://headscale:8080` | Headscale API address (inside the container network) |
| `HEADSCALE_API_KEY` | (empty) | Headscale API key, server-side only |
| `SETUP_TOKEN` | (empty) | One-time code for first-run admin password setup |
| `SERVER_URL` | `https://headscale.example.com` | Public login-server URL used in device join commands |
| `DATA_DIR` | `/data` | Directory holding the admin password hash (`auth.json`) |
| `PORT` | `3000` | UI backend listen port (inside the container) |

## Security

- The Headscale API key is used only by the backend; the browser only holds a login session and never sees the API key.
- The single admin password is hashed with PBKDF2-HMAC-SHA256 (240,000 iterations) in `data/auth.json`; the session cookie is HMAC-signed, `HttpOnly`, `SameSite=Lax`, valid for 7 days.
- Login and first-run setup attempts are rate-limited; first-run setup requires the `SETUP_TOKEN` generated at deploy time.
- `ui.env` contains the API key and setup token: chmod 600 and excluded by `.gitignore` — never share or commit it.

## Known limitations

- Serves plain HTTP (for LAN / tailnet use); put a reverse proxy such as Caddy in front for public HTTPS.
- When Headscale policy is in file mode without an ACL file configured, the ACL page is a read-only explanation and cannot save policy; switch to database mode to edit.

## License

[MIT](LICENSE) © 2026 HAO FU TECHNOLOGY CO., LTD.
