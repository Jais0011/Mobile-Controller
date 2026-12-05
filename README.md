# mobile-controller

An old iPhone as an always-on desk controller for a Mac mini and a Windows laptop.

```
iPhone (Safari, full screen)
   │  GET  /            ← dashboard served by the Mac
   │  POST /action/<name>  + X-Token header
   ├──────────────▶ Mac mini   :8765  server-mac/server.py  (AppleScript / shell)
   └──────────────▶ Windows    :8765  server-win/server.py  (PowerShell)
```

Each server runs only the commands in its `ACTIONS` dict, and the request can only pick a key from it. Every request must send the shared token, and requests from non-private IPs are refused.

## Setup

### 1. Token (once)

```sh
openssl rand -hex 24 > server-mac/token.txt
cp server-mac/token.txt server-win/token.txt
cp web/config.example.js web/config.local.js
```

`token.txt` and `config.local.js` are git-ignored. You can set `MC_TOKEN` instead of using `token.txt`.
Don't put the token in `config.local.js`: the Mac serves everything in `web/` without a token, so anyone on the network could read it. The token only goes on the phone (step 4).

### 2. Mac mini

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python server-mac/server.py
```

The first media action asks you to allow Terminal (or whatever runs Python) to control Music: say yes.
Open `http://Jasons-Mac-Mini.local:8765` on the phone to check it.

### 3. Windows laptop

Copy `server-win/` and `requirements.txt` over, then in PowerShell:

```powershell
py -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python server-win\server.py
```

- Allow Python through Windows Firewall when asked, on **Private** networks only.
- Run it in your logged-in session, for example with Task Scheduler "At log on" set to "Run only when user is logged on". A Windows service can't press media keys on your desktop.
- If `DESKTOP-M1OAC0G.local` doesn't resolve from the phone, set `win` in `config.local.js` to the laptop's IP address. Give the laptop a DHCP reservation so the address doesn't change. Also add that `IP:8765` to `MC_HOSTS` on the laptop, or it will answer 403.

### 4. iPhone

1. Open `http://Jasons-Mac-Mini.local:8765/#t=<token>` in Safari, then Share → **Add to Home Screen** from that page. Home Screen apps keep their own storage, so the saved link has to carry the token. The part after `#` stays on the phone and is never sent to the Mac.
2. Settings → Display & Brightness → Auto-Lock → **Never**. Keep it on a charger.
3. Optional: use Guided Access to lock the phone to this app.

## Adding a button

1. Add `"name": [argv...]` to `ACTIONS` in the right `server.py`. Use argv lists, not shell strings.
2. Add `["name", "Label"]` to that target's `buttons` in `web/app.js`.
3. Restart that server.

## Tests

```sh
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m playwright install webkit
.venv/bin/python -m pytest tests
```

The tests never run real commands: `subprocess.run` is faked.

- `test_servers.py` checks the token, whitelist, LAN filter, Host allowlist, static files and CORS on both servers.
- `test_consistency.py` checks that every button has a server action and every action has a button. It also checks that hostnames and ports agree between the config, CORS and the Host allowlists.
- `test_e2e.py` runs both servers for real and taps every button in WebKit at iPhone 12 size. Screenshots go to `tests/screenshots/`.

To try the dashboard by hand without anything actually happening:

```sh
MC_HOST=127.0.0.1 .venv/bin/python tests/fake_server.py mac /tmp/mac-actions.log
```

## Config (env vars)

| var | default | |
|---|---|---|
| `MC_TOKEN` | contents of `token.txt` | shared secret |
| `MC_HOST` | `0.0.0.0` | set to the machine's LAN IP to bind one interface only |
| `MC_PORT` | `8765` | |
| `MC_HOSTS` | `<hostname>.local:8765,localhost:8765,127.0.0.1:8765` | allowed `Host` headers, comma-separated. Add the machine's IP if you use it (blocks DNS rebinding) |
| `MC_ORIGINS` | `http://Jasons-Mac-Mini.local:8765` | Windows only: allowed CORS origins, comma-separated |
