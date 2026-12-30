#!/usr/bin/env python3
"""Headscale management UI. Python stdlib only.

Env:
  HEADSCALE_URL      e.g. http://headscale:8080
  HEADSCALE_API_KEY  bearer key, server-side only
  SETUP_TOKEN        one-time first-run setup token
  SERVER_URL         public login server for client commands, e.g. https://headscale.example.com
  DATA_DIR           auth state dir (default /data)
  PORT               listen port (default 3000)
"""
import hashlib, hmac, json, os, re, secrets, threading, time
import urllib.request, urllib.error, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HEADSCALE_URL = os.environ.get("HEADSCALE_URL", "http://headscale:8080").rstrip("/")
API_KEY = os.environ.get("HEADSCALE_API_KEY", "")
SETUP_TOKEN = os.environ.get("SETUP_TOKEN", "")
SERVER_URL = os.environ.get("SERVER_URL", "https://headscale.example.com")
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PORT = int(os.environ.get("PORT", "3000"))
STATIC = Path(__file__).parent / "static"
AUTH_FILE = DATA_DIR / "auth.json"
SESSION_TTL = 7 * 24 * 3600
_lock = threading.Lock()
_attempts = {}  # ip -> [timestamps]


def load_auth():
    try:
        return json.loads(AUTH_FILE.read_text())
    except Exception:
        return None


def save_auth(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = AUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.chmod(tmp, 0o600)
    tmp.replace(AUTH_FILE)


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 240_000)
    return salt, dk.hex()


def make_session(auth):
    exp = int(time.time()) + SESSION_TTL
    msg = f"{exp}.{auth.get('version', 1)}"
    sig = hmac.new(auth["secret"].encode(), msg.encode(), hashlib.sha256).hexdigest()
    return f"{msg}.{sig}"


def check_session(token):
    auth = load_auth()
    if not auth or not token:
        return False
    try:
        exp, ver, sig = token.split(".")
        if int(exp) < time.time() or int(ver) != auth.get("version", 1):
            return False
        msg = f"{exp}.{ver}"
        want = hmac.new(auth["secret"].encode(), msg.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, want)
    except Exception:
        return False


def rate_limited(ip):
    now = time.time()
    lst = [t for t in _attempts.get(ip, []) if now - t < 300]
    _attempts[ip] = lst
    return len(lst) >= 10


def note_attempt(ip):
    _attempts.setdefault(ip, []).append(time.time())


def hs(method, path, body=None):
    """Call Headscale REST API. Returns (status, parsed_json_or_text)."""
    url = HEADSCALE_URL + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode(errors="replace")
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"message": raw[:500]}
    except Exception as e:
        return 502, {"message": f"無法連線 Headscale API：{e}", "code": "headscale_unreachable", "detail": str(e)}


def clean_node(n):
    n = dict(n)
    for k in ("machineKey", "nodeKey", "discoKey", "preAuthKey"):
        n.pop(k, None)
    return n


class Handler(BaseHTTPRequestHandler):
    server_version = "headscale-ui/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers ----------
    def send_json(self, code, obj, extra_headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def session_token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            part = part.strip()
            if part.startswith("hsui_session="):
                return part.split("=", 1)[1]
        return ""

    def authed(self):
        return check_session(self.session_token())

    def csrf_ok(self):
        return self.headers.get("X-Requested-With") == "fetch"

    def cookie_header(self, token):
        return {"Set-Cookie": f"hsui_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"}

    # ---------- routing ----------
    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p in ("/", "/index.html"):
            body = (STATIC / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/healthz":
            return self.send_json(200, {"ok": True})
        if p == "/api/status":
            return self.send_json(200, {
                "setupNeeded": load_auth() is None,
                "authed": self.authed(),
                "serverUrl": SERVER_URL,
            })
        if not self.authed():
            return self.send_json(401, {"message": "尚未登入", "code": "not_logged_in"})
        if p == "/api/nodes":
            code, data = hs("GET", "/api/v1/node")
            if code == 200:
                data = {"nodes": [clean_node(n) for n in data.get("nodes", [])]}
            return self.send_json(code, data)
        if p == "/api/users":
            code, data = hs("GET", "/api/v1/user")
            return self.send_json(code, data)
        if p == "/api/preauthkeys":
            code, data = hs("GET", "/api/v1/preauthkey")
            return self.send_json(code, data)
        if p == "/api/policy":
            code, data = hs("GET", "/api/v1/policy")
            return self.send_json(code, data)
        return self.send_json(404, {"message": "not found"})

    def do_POST(self):
        self.handle_write("POST")

    def do_PUT(self):
        self.handle_write("PUT")

    def do_DELETE(self):
        self.handle_write("DELETE")

    def handle_write(self, method):
        p = urllib.parse.urlparse(self.path).path
        ip = self.client_address[0]
        if not self.csrf_ok():
            return self.send_json(403, {"message": "CSRF check failed"})
        body = self.read_json() if method in ("POST", "PUT") else {}

        # ---- auth endpoints ----
        if p == "/api/setup" and method == "POST":
            if load_auth() is not None:
                return self.send_json(400, {"message": "已經設定過密碼了，請直接登入", "code": "already_setup"})
            if rate_limited(ip):
                return self.send_json(429, {"message": "嘗試次數過多，請稍後再試", "code": "rate_limited"})
            token = str(body.get("token", ""))
            pw = str(body.get("password", ""))
            if not SETUP_TOKEN or not hmac.compare_digest(token, SETUP_TOKEN):
                note_attempt(ip)
                return self.send_json(403, {"message": "設定碼不正確", "code": "bad_setup_token"})
            if len(pw) < 8:
                return self.send_json(400, {"message": "密碼至少需要 8 個字元", "code": "password_too_short"})
            salt, digest = hash_pw(pw)
            auth = {"salt": salt, "hash": digest, "secret": secrets.token_hex(32), "version": 1}
            with _lock:
                if load_auth() is not None:
                    return self.send_json(400, {"message": "已經設定過密碼了，請直接登入", "code": "already_setup"})
                save_auth(auth)
            return self.send_json(200, {"ok": True}, self.cookie_header(make_session(auth)))

        if p == "/api/login" and method == "POST":
            auth = load_auth()
            if auth is None:
                return self.send_json(400, {"message": "尚未設定密碼，請先完成首次設定", "code": "setup_needed"})
            if rate_limited(ip):
                return self.send_json(429, {"message": "嘗試次數過多，請 5 分鐘後再試", "code": "rate_limited_login"})
            _, digest = hash_pw(str(body.get("password", "")), auth["salt"])
            if not hmac.compare_digest(digest, auth["hash"]):
                note_attempt(ip)
                return self.send_json(403, {"message": "密碼不正確", "code": "bad_password"})
            _attempts.pop(ip, None)
            return self.send_json(200, {"ok": True}, self.cookie_header(make_session(auth)))

        if p == "/api/logout" and method == "POST":
            return self.send_json(200, {"ok": True},
                {"Set-Cookie": "hsui_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})

        if not self.authed():
            return self.send_json(401, {"message": "尚未登入", "code": "not_logged_in"})

        if p == "/api/change-password" and method == "POST":
            auth = load_auth()
            _, digest = hash_pw(str(body.get("current", "")), auth["salt"])
            if not hmac.compare_digest(digest, auth["hash"]):
                return self.send_json(403, {"message": "目前密碼不正確", "code": "bad_current_password"})
            new = str(body.get("password", ""))
            if len(new) < 8:
                return self.send_json(400, {"message": "新密碼至少需要 8 個字元", "code": "new_password_too_short"})
            salt, digest = hash_pw(new)
            auth.update({"salt": salt, "hash": digest, "version": auth.get("version", 1) + 1})
            with _lock:
                save_auth(auth)
            return self.send_json(200, {"ok": True}, self.cookie_header(make_session(auth)))

        # ---- nodes ----
        m = re.fullmatch(r"/api/nodes/(\d+)/(rename|expire|tags|approve-routes)", p)
        if m and method == "POST":
            nid, action = m.groups()
            if action == "rename":
                name = urllib.parse.quote(str(body.get("name", "")).strip(), safe="")
                if not name:
                    return self.send_json(400, {"message": "名稱不能為空", "code": "name_empty"})
                code, data = hs("POST", f"/api/v1/node/{nid}/rename/{name}")
            elif action == "expire":
                code, data = hs("POST", f"/api/v1/node/{nid}/expire")
            elif action == "tags":
                tags = [str(t).strip() for t in body.get("tags", []) if str(t).strip()]
                code, data = hs("POST", f"/api/v1/node/{nid}/tags", {"tags": tags})
            else:
                routes = [str(r).strip() for r in body.get("routes", []) if str(r).strip()]
                code, data = hs("POST", f"/api/v1/node/{nid}/approve_routes", {"routes": routes})
            if code == 200 and isinstance(data, dict) and "node" in data:
                data = {"node": clean_node(data["node"])}
            return self.send_json(code, data)

        m = re.fullmatch(r"/api/nodes/(\d+)", p)
        if m and method == "DELETE":
            code, data = hs("DELETE", f"/api/v1/node/{m.group(1)}")
            return self.send_json(code, data)

        # ---- register device by machine key ----
        if p == "/api/register" and method == "POST":
            key = str(body.get("key", "")).strip()
            user_name = str(body.get("userName", "")).strip()
            user_id = str(body.get("userId", "")).strip()
            if not key or not (user_name or user_id):
                return self.send_json(400, {"message": "請提供 machine key 與使用者", "code": "register_missing"})
            # extract auth id if user pasted a full registration URL
            mm = re.search(r"(hskey-authreq-[A-Za-z0-9_\-]+)", key)
            auth_id = mm.group(1) if mm else key
            code, data = hs("POST", "/api/v1/auth/register",
                            {"user": user_id or user_name, "authId": auth_id})
            if code != 200:
                q = urllib.parse.urlencode({"user": user_name or user_id, "key": auth_id})
                code2, data2 = hs("POST", f"/api/v1/node/register?{q}")
                if code2 == 200:
                    code, data = code2, data2
            if code == 200 and isinstance(data, dict) and "node" in data:
                data = {"node": clean_node(data["node"])}
            return self.send_json(code, data)

        # ---- users ----
        if p == "/api/users" and method == "POST":
            name = str(body.get("name", "")).strip()
            if not name:
                return self.send_json(400, {"message": "使用者名稱不能為空", "code": "user_name_empty"})
            code, data = hs("POST", "/api/v1/user", {"name": name})
            return self.send_json(code, data)
        m = re.fullmatch(r"/api/users/(\d+)/rename", p)
        if m and method == "POST":
            name = str(body.get("name", "")).strip()
            if not re.fullmatch(r"[A-Za-z0-9._@-]+", name):
                return self.send_json(400, {"message": "使用者名稱只能包含英文字母、數字與 - _ . @", "code": "user_name_invalid"})
            code, data = hs("POST", f"/api/v1/user/{m.group(1)}/rename/{urllib.parse.quote(name, safe='')}")
            return self.send_json(code, data)
        m = re.fullmatch(r"/api/users/(\d+)", p)
        if m and method == "DELETE":
            code, data = hs("DELETE", f"/api/v1/user/{m.group(1)}")
            return self.send_json(code, data)

        # ---- pre-auth keys ----
        if p == "/api/preauthkeys" and method == "POST":
            hours = body.get("expirationHours")
            payload = {
                "user": str(body.get("userId", "")),
                "reusable": bool(body.get("reusable")),
                "ephemeral": bool(body.get("ephemeral")),
                "aclTags": [str(t).strip() for t in body.get("aclTags", []) if str(t).strip()],
            }
            if hours:
                try:
                    hours = float(hours)
                except (TypeError, ValueError):
                    return self.send_json(400, {"message": "有效時間格式不正確", "code": "expiration_invalid"})
                if hours <= 0 or hours > 6000 * 24:
                    return self.send_json(400, {"message": "有效時間最多 6000 天", "code": "expiration_too_long"})
                exp = time.time() + hours * 3600
                payload["expiration"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp))
            code, data = hs("POST", "/api/v1/preauthkey", payload)
            return self.send_json(code, data)
        m = re.fullmatch(r"/api/preauthkeys/(\d+)/expire", p)
        if m and method == "POST":
            code, data = hs("POST", "/api/v1/preauthkey/expire", {"id": m.group(1)})
            return self.send_json(code, data)
        m = re.fullmatch(r"/api/preauthkeys/(\d+)", p)
        if m and method == "DELETE":
            code, data = hs("DELETE", f"/api/v1/preauthkey?id={m.group(1)}")
            return self.send_json(code, data)

        # ---- policy ----
        if p == "/api/policy/check" and method == "POST":
            code, data = hs("POST", "/api/v1/policy/check", {"policy": str(body.get("policy", ""))})
            return self.send_json(code, data)
        if p == "/api/policy" and method == "PUT":
            policy = str(body.get("policy", ""))
            code, data = hs("POST", "/api/v1/policy/check", {"policy": policy})
            if code != 200:
                return self.send_json(code, data)
            code, data = hs("PUT", "/api/v1/policy", {"policy": policy})
            return self.send_json(code, data)

        return self.send_json(404, {"message": "not found"})


if __name__ == "__main__":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"headscale-ui listening on :{PORT}, headscale={HEADSCALE_URL}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
