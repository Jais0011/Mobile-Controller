"""End to end: both servers running for real (commands faked), dashboard loaded
in WebKit (Safari's engine) at iPhone 12 size, every button tapped.

The Mac page is on localhost:18765 and the Windows server on 127.0.0.1:18766,
so the Windows calls are genuinely cross-origin, as on the real network.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from conftest import MAC, ROOT, TOKEN, WIN

pw = pytest.importorskip("playwright.sync_api")

MAC_URL, WIN_URL = "http://localhost:18765", "http://127.0.0.1:18766"
PHONE_URL = f"{MAC_URL}/#t={TOKEN}"  # what the Home Screen bookmark opens
SHOTS = Path(os.environ.get("MC_SHOTS", ROOT / "tests" / "screenshots"))


def start(name, port, hosts, log, web=None, origins=None):
    env = {**os.environ, "MC_TOKEN": TOKEN, "MC_HOST": "127.0.0.1", "MC_PORT": str(port), "MC_HOSTS": hosts}
    if origins:
        env["MC_ORIGINS"] = origins
    args = [sys.executable, str(ROOT / "tests" / "fake_server.py"), name, str(log)] + ([str(web)] if web else [])
    proc = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"http://{hosts.split(',')[0]}/ping", headers={"X-Token": TOKEN}), timeout=1)
            return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError(f"{name} server did not start")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    web = tmp / "web"
    shutil.copytree(ROOT / "web", web, ignore=shutil.ignore_patterns("config.local.js", "config.js"))
    (web / "config.local.js").write_text(
        (ROOT / "web" / "config.example.js").read_text().replace("http://DESKTOP-M1OAC0G.local:8765", WIN_URL))
    logs = {"mac": tmp / "mac.log", "win": tmp / "win.log"}
    for log in logs.values():
        log.touch()
    procs = {
        "mac": start("mac", 18765, "localhost:18765", logs["mac"], web=web),
        "win": start("win", 18766, "127.0.0.1:18766", logs["win"], origins=MAC_URL),
    }
    yield logs, procs
    for p in procs.values():
        p.kill()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.webkit.launch()
        yield p, b
        b.close()


def new_page(browser, **ctx):
    p, b = browser
    page = b.new_context(**{**p.devices["iPhone 12"], **ctx}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page, errors


def logged(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_dashboard_taps_reach_the_right_server(env, browser):
    logs, _ = env
    page, errors = new_page(browser)
    page.goto(PHONE_URL)
    sections = page.locator("section")
    assert sections.count() == 2
    assert page.locator("#error").is_hidden()
    for i in range(2):
        pw.expect(sections.nth(i).locator(".dot")).to_have_class("dot up", timeout=5000)

    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SHOTS / "iphone12-portrait.png", full_page=True)

    for i, (target, mod) in enumerate((("mac", MAC), ("win", WIN))):
        buttons = sections.nth(i).locator("button")
        assert buttons.count() == len(mod.ACTIONS)
        for j in range(buttons.count()):
            btn = buttons.nth(j)
            action = btn.get_attribute("data-action")
            before = len(logged(logs[target]))
            btn.tap()
            pw.expect(btn).to_have_class(re.compile(r"\bok\b"), timeout=5000)
            assert logged(logs[target])[before:] == [mod.ACTIONS[action]], (target, action)

    assert len(logged(logs["mac"])) == len(MAC.ACTIONS) and len(logged(logs["win"])) == len(WIN.ACTIONS)
    assert errors == []


def test_landscape_layout(env, browser):
    page, errors = new_page(browser, viewport={"width": 844, "height": 390}, is_mobile=True)
    page.goto(PHONE_URL)
    a, b = (page.locator("section").nth(i).bounding_box() for i in range(2))
    assert abs(a["y"] - b["y"]) < 1 and a["x"] < b["x"], "panels should sit side by side"
    page.screenshot(path=SHOTS / "iphone12-landscape.png")
    assert errors == []


def test_wrong_token_shows_failure_and_runs_nothing(env, browser):
    logs, _ = env
    page, _ = new_page(browser)
    page.goto(f"{MAC_URL}/#t={'x' * 48}")
    before = {k: len(logged(v)) for k, v in logs.items()}
    for i in range(2):
        pw.expect(page.locator("section").nth(i).locator(".dot")).to_have_class("dot down", timeout=5000)
        btn = page.locator("section").nth(i).locator("button").first
        btn.tap()
        pw.expect(btn).to_have_class(re.compile(r"\bfail\b"), timeout=5000)
    assert {k: len(logged(v)) for k, v in logs.items()} == before


def test_missing_config_shows_banner(env, browser):
    page, _ = new_page(browser)
    page.route("**/config.local.js", lambda r: r.fulfill(status=404, body=""))
    page.goto(PHONE_URL)
    pw.expect(page.locator("#error")).to_be_visible()
    assert page.locator("section").count() == 0


def test_missing_token_shows_banner(env, browser):
    page, _ = new_page(browser)
    page.goto(MAC_URL)
    pw.expect(page.locator("#error")).to_be_visible()
    assert page.locator("section").count() == 0


def test_token_is_remembered_and_never_sent_to_mac(env, browser):
    page, _ = new_page(browser)
    page.goto(PHONE_URL)
    pw.expect(page.locator("section").first.locator(".dot")).to_have_class("dot up", timeout=5000)
    page.goto(MAC_URL)  # later visit without the #t= link: token comes from localStorage
    pw.expect(page.locator("section").first.locator(".dot")).to_have_class("dot up", timeout=5000)
    js = page.request.get(f"{MAC_URL}/config.local.js").text()
    assert TOKEN not in js


def test_windows_offline_turns_red(env, browser):
    """Runs last: stops the Windows server."""
    _, procs = env
    procs["win"].kill()
    procs["win"].wait()
    page, _ = new_page(browser)
    page.goto(PHONE_URL)
    win = page.locator("section").nth(1)
    pw.expect(win.locator(".dot")).to_have_class("dot down", timeout=6000)
    pw.expect(page.locator("section").nth(0).locator(".dot")).to_have_class("dot up")
    btn = win.locator("button").first
    btn.tap()
    pw.expect(btn).to_have_class(re.compile(r"\bfail\b"), timeout=6000)
