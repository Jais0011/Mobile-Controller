"""Mac mini server: serves the dashboard (../web) and runs whitelisted Mac actions.

The phone POSTs /action/<name> with an X-Token header. <name> must be a key in
ACTIONS; nothing from the request is ever passed to a shell.
"""
import hmac
import ipaddress
import os
import subprocess
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

HERE = Path(__file__).resolve().parent
WEB_DIR = HERE.parent / "web"
HOST = os.environ.get("MC_HOST", "0.0.0.0")  # set to the Mac's LAN IP to bind one interface only
PORT = int(os.environ.get("MC_PORT", "8765"))
# Host headers we answer to. Blocks DNS rebinding (a web page re-pointing its own domain at this machine).
# Add the Mac's LAN IP here (e.g. "192.168.1.20:8765") if you open the dashboard by IP.
ALLOWED_HOSTS = {h.strip().lower() for h in os.environ.get(
    "MC_HOSTS", f"Jasons-Mac-Mini.local:{PORT},localhost:{PORT},127.0.0.1:{PORT}").split(",")}


def load_token() -> str:
    token_file = HERE / "token.txt"
    token = os.environ.get("MC_TOKEN") or (token_file.read_text().strip() if token_file.exists() else "")
    if len(token) < 32:
        raise SystemExit("No token. Run: openssl rand -hex 24 > server-mac/token.txt (or set MC_TOKEN)")
    return token


TOKEN = load_token().encode()

PLAYER = "Music"  # change to "Spotify" if that's what you use — same verbs work for both


def osa(script: str) -> list[str]:
    return ["osascript", "-e", script]


ACTIONS: dict[str, list[str]] = {
    "vol_up":     osa("set volume output volume ((output volume of (get volume settings)) + 6)"),
    "vol_down":   osa("set volume output volume ((output volume of (get volume settings)) - 6)"),
    "mute":       osa("set volume output muted not (output muted of (get volume settings))"),
    "play_pause": osa(f'tell application "{PLAYER}" to playpause'),
    "next":       osa(f'tell application "{PLAYER}" to next track'),
    "prev":       osa(f'tell application "{PLAYER}" to previous track'),
    "lock":       ["pmset", "displaysleepnow"],  # locks if "require password immediately" is on
    "safari":     ["open", "-a", "Safari"],
    "terminal":   ["open", "-a", "Terminal"],
    "finder":     ["open", "-a", "Finder"],
}

app = Flask(__name__, static_folder=None)


@app.before_request
def lan_only():
    if not request.remote_addr:
        abort(403)
    ip = ipaddress.ip_address(request.remote_addr)
    if not (ip.is_private or ip.is_loopback) or request.host.lower() not in ALLOWED_HOSTS:
        abort(403)


def require_token():
    if not hmac.compare_digest(request.headers.get("X-Token", "").encode(), TOKEN):
        abort(401)


@app.get("/ping")
def ping():
    require_token()
    return jsonify(ok=True, host="mac")


@app.post("/action/<name>")
def action(name: str):
    require_token()
    cmd = ACTIONS.get(name)
    if cmd is None:
        abort(404)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return jsonify(ok=False, error="timeout"), 504
    if r.returncode != 0:
        return jsonify(ok=False, error=r.stderr.strip()[-300:]), 500
    return jsonify(ok=True)


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html", max_age=0)


@app.get("/<path:path>")
def static_files(path: str):
    return send_from_directory(WEB_DIR, path, max_age=0)


if __name__ == "__main__":
    app.run(host=HOST, port=PORT)
