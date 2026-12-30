# HeadScaleUIA

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Website](https://img.shields.io/badge/Website-hhz--168.github.io%2FHeadScaleUIA-teal.svg)](https://hhz-168.github.io/HeadScaleUIA/)
[![GitHub](https://img.shields.io/badge/GitHub-hhz--168%2FHeadScaleUIA-black.svg)](https://github.com/hhz-168/HeadScaleUIA)

**繁體中文** | [English](README.md)

取代 Headplane 的自製 [Headscale](https://headscale.net/) 管理介面：繁中／英文雙語介面（跟隨瀏覽器語言，可切換）、深色主題、單一管理員密碼登入。後端只有 Python 標準函式庫、前端單一 HTML 檔，沒有外部相依、沒有 CDN，部署就是一個小容器。

![儀表板](docs/screenshots/dashboard.png)

> 畫面為 mock 假資料示意圖，非真實 tailnet 資料。

## 功能

- **儀表板**：裝置總數、線上／離線、使用者數、待核准路由一覽，最近活動的裝置清單。
- **裝置管理**：依使用者篩選；改名、標籤、設為過期、刪除；核准／撤銷路由（含 `0.0.0.0/0`、`::/0` exit node）。
- **新增裝置**：兩種方式擇一——產生 Pre-auth Key，在新裝置執行一行指令自動加入；或貼上 Machine Key 註冊碼／連結核准加入。
- **使用者管理**：新增、改名、刪除使用者，顯示每位使用者的裝置數。
- **Pre-auth Key**：產生（可重複使用、Ephemeral、到期時間從 1 小時到自訂天數）、查看狀態、複製、撤銷、刪除。
- **ACL 政策**：檢視與編輯 HuJSON 政策，儲存前先驗證格式（database 模式可編輯；file 模式為唯讀說明）。
- **設定**：變更管理員密碼、查看登入伺服器、複製加入指令。
- **雙語介面**：繁體中文與 English，預設跟隨瀏覽器語言，登入頁與側欄可切換並記住選擇。
- **登入保護**：首次使用以一次性 `SETUP_TOKEN` 設定管理員密碼；密碼以 PBKDF2 雜湊保存，登入／設定嘗試有次數限制。

## 畫面預覽

### 裝置管理

![裝置管理](docs/screenshots/devices.png)

### 新增裝置（Pre-auth Key）

![新增裝置](docs/screenshots/add-device.png)

## 架構

- `server.py`：Python stdlib 後端，無外部相依。代理 Headscale REST API（`/api/v1/...`），Headscale API key 只存在伺服器端，瀏覽器拿不到。
- `static/index.html`：單檔前端，無 CDN。
- `Dockerfile`：`python:3.12-alpine`，容器內 port 3000，健康檢查 `/healthz`。
- `deploy.sh`：Synology NAS 範例部署腳本（路徑、網路、port 都可自行調整）。

## 快速開始

前提：已經有一台運作中的 Headscale，並能取得它的 API key（在 Headscale 主機上執行 `headscale apikeys create` 建立），UI 容器要連得到 Headscale 的 API（範例用同一個 Docker 網路 `headscale-net` 連 `headscale:8080`）。

### 方式一：Docker

```sh
docker build -t headscale-ui .

docker run -d --name headscale-ui --restart unless-stopped \
  --network headscale-net -p 3031:3000 \
  -e HEADSCALE_URL=http://headscale:8080 \
  -e HEADSCALE_API_KEY=<你的 Headscale API key> \
  -e SETUP_TOKEN=<自己想一組一次性設定碼> \
  -e SERVER_URL=https://headscale.example.com \
  -v "$PWD/data:/data" \
  headscale-ui
```

`SERVER_URL` 是裝置加入時用的公開登入伺服器網址（把 `headscale.example.com` 換成你的網域），會出現在新增裝置的一行指令裡。啟動後開 `http://<主機>:3031`，首次使用輸入 `SETUP_TOKEN` 並設定管理員密碼即可。

### 方式二：NAS 範例腳本 deploy.sh

把本目錄同步到 NAS（範例路徑 `/volume1/docker/headscale-ui/`，可自行調整）後執行：

```sh
SERVER_URL=https://headscale.example.com ./deploy.sh
```

`deploy.sh` 只在 `ui.env` 不存在時，自動在 NAS 上建立新的 Headscale API key 與 setup token 寫入 `ui.env`（chmod 600，不印出）；`SERVER_URL` 也會寫入首次建立的 `ui.env`，之後要改網域直接編輯 `ui.env` 再重建容器。容器加入 `headscale-net` 網路連 `headscale:8080`，對外 port 3031。

### 忘記管理員密碼

刪除 `data/auth.json`，並把 `ui.env` 的 `SETUP_TOKEN` 換成新值，然後執行 `./deploy.sh` 重建容器（單純 `docker restart` 不會重新讀取 env 檔）即可重新設定。

## 環境變數

| 變數 | 預設值 | 說明 |
| --- | --- | --- |
| `HEADSCALE_URL` | `http://headscale:8080` | Headscale API 位址（容器網路內） |
| `HEADSCALE_API_KEY` | （空） | Headscale API key，只存在伺服器端 |
| `SETUP_TOKEN` | （空） | 首次設定管理員密碼的一次性設定碼 |
| `SERVER_URL` | `https://headscale.example.com` | 公開登入伺服器網址，用於產生裝置加入指令 |
| `DATA_DIR` | `/data` | 管理員密碼雜湊（`auth.json`）存放目錄 |
| `PORT` | `3000` | UI 後端監聽 port（容器內） |

## 安全說明

- Headscale API key 只在後端使用，瀏覽器端只拿到登入 session，拿不到 API key。
- 單一管理員密碼以 PBKDF2-HMAC-SHA256（240,000 次迭代）雜湊存在 `data/auth.json`；session cookie 為 HMAC 簽章、`HttpOnly`、`SameSite=Lax`，效期 7 天。
- 登入與首次設定有嘗試次數限制；首次設定必須持有部署時產生的 `SETUP_TOKEN`。
- `ui.env` 含 API key 與 setup token，權限 chmod 600 且已被 `.gitignore` 排除，不要外流、不要 commit。

## 已知限制

- 目前走 HTTP（LAN／tailnet 內使用）；要對外提供 HTTPS，需再加 Caddy 等反向代理。
- Headscale policy 為 file 模式且未指定 ACL 檔案時，ACL 頁面為唯讀說明，無法直接儲存政策；改成 database 模式後即可編輯。

## 授權

[MIT](LICENSE) © 2026 HAO FU TECHNOLOGY CO., LTD.
