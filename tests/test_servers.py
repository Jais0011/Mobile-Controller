"""Unit tests for both servers (shared behaviour runs once per server)."""
import pytest

from conftest import BASE, MAC, TOKEN, WIN, auth


def get(server, path, **kw):
    name, _, client = server
    return client.get(path, base_url=BASE[name], **kw)


def post(server, path, **kw):
    name, _, client = server
    return client.post(path, base_url=BASE[name], **kw)


# --- token -----------------------------------------------------------------

def test_ping_with_token(server):
    r = get(server, "/ping", headers=auth())
    assert r.status_code == 200 and r.json == {"ok": True, "host": server[0]}


@pytest.mark.parametrize("headers", [{}, {"X-Token": "wrong"}, {"X-Token": TOKEN[:-1]}, {"X-Token": "ü" * 48}])
def test_bad_token_rejected(server, runner, headers):
    assert get(server, "/ping", headers=headers).status_code == 401
    assert post(server, "/action/mute", headers=headers).status_code == 401
    assert runner.calls == []


# --- whitelist ---------------------------------------------------------------

def test_every_action_runs_its_exact_argv(server, runner):
    _, mod, _ = server
    for name, argv in mod.ACTIONS.items():
        r = post(server, f"/action/{name}", headers=auth())
        assert r.status_code == 200 and r.json == {"ok": True}, name
        cmd, kwargs = runner.calls[-1]
        assert cmd == argv and "shell" not in kwargs and kwargs["timeout"] == 10
    assert len(runner.calls) == len(mod.ACTIONS)


def test_actions_are_plain_argv_lists(server):
    for name, argv in server[1].ACTIONS.items():
        assert isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv), name


@pytest.mark.parametrize("name", ["nope", "mute;rm -rf ~", "mute%20&&%20calc", "MUTE", "__class__"])
def test_unknown_action_404_and_nothing_runs(server, runner, name):
    assert post(server, f"/action/{name}", headers=auth()).status_code == 404
    assert runner.calls == []


def test_get_cannot_trigger_action(server, runner):
    assert get(server, "/action/mute", headers=auth()).status_code in (404, 405)
    assert runner.calls == []


def test_failed_command_reports_500(server, runner):
    runner.returncode, runner.stderr = 1, "boom"
    r = post(server, "/action/mute", headers=auth())
    assert r.status_code == 500 and r.json == {"ok": False, "error": "boom"}


def test_timeout_reports_504(server, runner):
    runner.raise_timeout = True
    r = post(server, "/action/mute", headers=auth())
    assert r.status_code == 504 and r.json["ok"] is False


# --- LAN only ----------------------------------------------------------------

@pytest.mark.parametrize("ip,ok", [
    ("192.168.1.50", True), ("10.0.0.7", True), ("172.16.4.2", True), ("127.0.0.1", True),
    ("8.8.8.8", False), ("1.1.1.1", False), ("100.64.0.1", False),
])
def test_remote_address_filter(server, ip, ok):
    r = get(server, "/ping", headers=auth(), environ_overrides={"REMOTE_ADDR": ip})
    assert (r.status_code == 200) is ok


# --- Host allowlist (DNS rebinding) ------------------------------------------

@pytest.mark.parametrize("host,ok", [
    ("{h}", True), ("{h_lower}", True), ("localhost:8765", True), ("127.0.0.1:8765", True),
    ("evil.example:8765", False), ("evil.example", False), ("{h_noport}", False), ("192.168.1.20:8765", False),
])
def test_host_allowlist(server, runner, host, ok):
    h = BASE[server[0]].removeprefix("http://")
    host = host.format(h=h, h_lower=h.lower(), h_noport=h.split(":")[0])
    r = get(server, "/ping", headers={**auth(), "Host": host})
    assert (r.status_code == 200) is ok
    r = post(server, "/action/mute", headers={**auth(), "Host": host})
    assert (r.status_code == 200) is ok
    assert len(runner.calls) == (1 if ok else 0)


# --- token loading -----------------------------------------------------------

@pytest.mark.parametrize("mod", [MAC, WIN], ids=["mac", "win"])
def test_short_or_missing_token_refuses_to_start(mod, monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "HERE", tmp_path)
    monkeypatch.delenv("MC_TOKEN")
    with pytest.raises(SystemExit):
        mod.load_token()
    (tmp_path / "token.txt").write_text("short\n")
    with pytest.raises(SystemExit):
        mod.load_token()
    (tmp_path / "token.txt").write_text("a" * 48 + "\n")
    assert mod.load_token() == "a" * 48


# --- Mac: static files ---------------------------------------------------------

@pytest.fixture
def mac(runner):
    c = MAC.app.test_client()
    c.environ_base["REMOTE_ADDR"] = "192.168.1.50"
    return lambda path, **kw: c.get(path, base_url=BASE["mac"], **kw)


def test_mac_serves_dashboard(mac):
    r = mac("/")
    assert r.status_code == 200 and b"app.js" in r.data and "no-cache" in r.headers["Cache-Control"]
    for f in ("app.js", "style.css", "config.example.js"):
        assert mac(f"/{f}").status_code == 200, f


@pytest.mark.parametrize("path", ["/../server-mac/token.txt", "/%2e%2e/server-mac/token.txt",
                                  "/..%2fserver-mac%2ftoken.txt", "/../README.md", "/missing.js"])
def test_mac_static_no_traversal(mac, path):
    assert mac(path).status_code == 404


def test_mac_static_needs_lan_and_host(mac):
    assert mac("/", headers={"Host": "evil.example:8765"}).status_code == 403
    assert mac("/", environ_overrides={"REMOTE_ADDR": "8.8.8.8"}).status_code == 403


# --- Windows: CORS -----------------------------------------------------------

def preflight(origin, method="POST"):
    c = WIN.app.test_client()
    return c.options("/action/mute", base_url=BASE["win"], headers={
        "Origin": origin, "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "x-token"})


@pytest.mark.parametrize("origin", ["http://Jasons-Mac-Mini.local:8765", "http://jasons-mac-mini.local:8765"])
def test_win_cors_allows_dashboard_origin(origin):
    r = preflight(origin)
    assert r.status_code == 200
    assert r.headers["Access-Control-Allow-Origin"].lower() == origin.lower()
    assert "x-token" in r.headers["Access-Control-Allow-Headers"].lower()
    assert "POST" in r.headers["Access-Control-Allow-Methods"]


@pytest.mark.parametrize("origin", ["http://evil.example", "http://Jasons-Mac-Mini.local:9999",
                                    "https://Jasons-Mac-Mini.local:8765", "http://192.168.1.20:8765"])
def test_win_cors_rejects_other_origins(origin):
    assert "Access-Control-Allow-Origin" not in preflight(origin).headers


def test_win_hides_console_window(runner):
    c = WIN.app.test_client()
    c.post("/action/mute", base_url=BASE["win"], headers=auth())
    assert runner.calls[0][1]["creationflags"] == WIN.NO_WINDOW
