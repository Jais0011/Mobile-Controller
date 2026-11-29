"""Windows laptop server: runs whitelisted PowerShell actions.

The dashboard is served from the Mac, so requests here are cross-origin; CORS is
limited to that origin. <name> must be a key in ACTIONS; nothing from the request
is ever passed to a shell.

Run it in your logged-in session (not as a service), or the media/volume keys
and screen-off won't reach your desktop.
"""
import hmac
import ipaddress
import os
import subprocess
from pathlib import Path

from flask import Flask, abort, jsonify, request
from flask_cors import CORS

HERE = Path(__file__).resolve().parent
HOST = os.environ.get("MC_HOST", "0.0.0.0")  # set to the laptop's LAN IP to bind one interface only
PORT = int(os.environ.get("MC_PORT", "8765"))
# Host headers we answer to. Blocks DNS rebinding (a web page re-pointing its own domain at this machine).
# Add the laptop's LAN IP here (e.g. "192.168.1.30:8765") if config.local.js uses the IP.
ALLOWED_HOSTS = {h.strip().lower() for h in os.environ.get(
    "MC_HOSTS", f"DESKTOP-M1OAC0G.local:{PORT},localhost:{PORT},127.0.0.1:{PORT}").split(",")}
ALLOWED_ORIGINS =os.environ.get("MC_ORIGINS", "http://Jasons-Mac-Mini.local:8765").split(",")


def load_token() -> str:
    token_file = HERE / "token.txt"
    token = os.environ.get("MC_TOKEN") or (token_file.read_text().strip() if token_file.exists() else "")
    if len(token) < 32:
        raise SystemExit("No token. Copy server-mac/token.txt to server-win/token.txt (or set MC_TOKEN)")
    return token


TOKEN = load_token().encode()


def ps(script: str) -> list[str]:
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


def key(code: int) -> list[str]:
    """Press a virtual media/volume key."""
    return ps(f"(New-Object -ComObject WScript.Shell).SendKeys([char]{code})")


SCREEN_OFF = (
    "(Add-Type -Name U -Namespace W -PassThru -MemberDefinition "
    "'[DllImport(\"user32.dll\")] public static extern bool PostMessage(int h, int m, int w, int l);')"
    "::PostMessage(0xFFFF, 0x0112, 0xF170, 2)"
)

ACTIONS: dict[str, list[str]] = {
    "vol_up":     key(175),
    "vol_down":   key(174),
    "mute":       key(173),
    "play_pause": key(179),
    "next":       key(176),
    "prev":       key(177),
    "lock":       ["rundll32.exe", "user32.dll,LockWorkStation"],
    "screen_off": ps(SCREEN_OFF),
    "explorer":   ps("Start-Process explorer"),
    "taskmgr":    ps("Start-Process taskmgr"),
}

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # stops a console window flashing up

app = Flask(__name__)
CORS(app, origins=ALLOWED_ORIGINS, allow_headers=["X-Token"], methods=["GET", "POST"])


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
    return jsonify(ok=True, host="win")


@app.post("/action/<name>")
def action(name: str):
    require_token()
    cmd = ACTIONS.get(name)
    if cmd is None:
        abort(404)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        return jsonify(ok=False, error="timeout"), 504
    if r.returncode != 0:
        return jsonify(ok=False, error=r.stderr.strip()[-300:]), 500
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host=HOST, port=PORT)
