"""Checks that the separate pieces agree: dashboard buttons <-> server
whitelists, and the hostnames/ports used by config, CORS and Host allowlists."""
import re
from urllib.parse import urlsplit

from conftest import MAC, ROOT, WIN

APP_JS = (ROOT / "web" / "app.js").read_text()
CONFIG = (ROOT / "web" / "config.example.js").read_text()


def layout_actions():
    """{target: [action, ...]} parsed from LAYOUT in app.js."""
    out = {}
    for block in re.split(r'target:\s*"', APP_JS)[1:]:
        target = block.split('"', 1)[0]
        buttons = block.split("buttons:", 1)[1].split("],\n  }", 1)[0]
        out[target] = re.findall(r'\[\s*"(\w+)"\s*,', buttons)
    return out


def test_layout_parses():
    assert set(layout_actions()) == {"mac", "win"}


def test_buttons_match_whitelists_exactly():
    layout = layout_actions()
    for target, mod in (("mac", MAC), ("win", WIN)):
        buttons = layout[target]
        assert len(buttons) == len(set(buttons)), f"duplicate button on {target}"
        assert set(buttons) - set(mod.ACTIONS) == set(), f"{target}: buttons with no server action"
        assert set(mod.ACTIONS) - set(buttons) == set(), f"{target}: server actions with no button"


def test_config_targets_point_at_servers():
    win_url = re.search(r'win:\s*"([^"]+)"', CONFIG).group(1)
    assert re.search(r'mac:\s*""', CONFIG), "mac should be same-origin"
    assert urlsplit(win_url).netloc.lower() in WIN.ALLOWED_HOSTS
    assert urlsplit(win_url).port == WIN.PORT


def test_dashboard_origin_is_served_by_mac():
    """The origin Windows trusts for CORS must be the host the Mac answers to."""
    for origin in WIN.ALLOWED_ORIGINS:
        assert urlsplit(origin).netloc.lower() in MAC.ALLOWED_HOSTS


def test_same_port_everywhere():
    assert MAC.PORT == WIN.PORT == 8765


def test_secrets_are_gitignored():
    ignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "web/config.local.js" in ignore and "**/token.txt" in ignore
    assert '<script src="config.local.js">' in (ROOT / "web" / "index.html").read_text()


def test_served_config_holds_no_token():
    """The Mac serves web/ to anyone on the network, so the token must not be in it."""
    assert not re.search(r"\btoken\s*:", CONFIG)
