# HeadScaleUIA

取代 Headplane 的自製 Headscale 管理介面，繁體中文、深色主題、單一管理員密碼登入。

## 畫面預覽

以下為 mock 假資料示意圖，非真實 tailnet 資料。

### 儀表板

![儀表板](docs/screenshots/dashboard.png)

### 裝置管理

![裝置管理](docs/screenshots/devices.png)

### 新增裝置（Pre-auth Key）

![新增裝置](docs/screenshots/add-device.png)

## 架構

- `server.py`：Python stdlib 後端，無外部相依。代理 Headscale REST API（`/api/v1/...`），API key 只存在伺服器端。
- `static/index.html`：單檔前端，無 CDN。
- 範例部署在 Synology NAS `/volume1/docker/headscale-ui/`，容器 `headscale-ui`，加入 `headscale-net` 網路連 `headscale:8080`，對外 port 3031。
- 密碼以 PBKDF2 雜湊存在 `data/auth.json`；首次設定需要 `ui.env` 裡的一次性 `SETUP_TOKEN`。
- `ui.env`（chmod 600）含 Headscale API key 與 setup token，不要外流。

## 重新部署

把本目錄同步到 NAS `/volume1/docker/headscale-ui/`（範例路徑，可自行調整）後，設定你自己的 Headscale 對外網址再執行：`SERVER_URL=https://headscale.example.com ./deploy.sh`（把 example.com 換成你的網域；`SERVER_URL` 會寫入首次建立的 `ui.env`，之後要改網域直接編輯 `ui.env`）。
`deploy.sh` 只在 `ui.env` 不存在時建立新的 Headscale API key 與 setup token。

## 忘記管理員密碼

在 NAS 刪除 `/volume1/docker/headscale-ui/data/auth.json`，並把 `ui.env` 的 `SETUP_TOKEN` 換成新值，然後執行 `./deploy.sh` 重建容器（單純 `docker restart` 不會重新讀取 env 檔）即可重新設定。

## 已知限制

- 目前走 HTTP（LAN / tailnet 內使用）；對外 HTTPS 需再加 Caddy 反向代理。
- Headscale policy 為 file 模式且未指定 ACL 檔案時，ACL 頁面為唯讀說明，無法直接儲存政策；改成 database 模式後即可編輯。
