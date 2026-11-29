"""Shared test setup. Loads both servers as modules with a test token and the
default host/port/origin settings. Commands never run: see `runner`."""
import os
import subprocess

import pytest

from loader import ROOT, load_server

TOKEN = "t" * 48

# Server modules read config at import, so set it before loading them.
os.environ["MC_TOKEN"] = TOKEN
for var in ("MC_HOST", "MC_PORT", "MC_HOSTS", "MC_ORIGINS"):
    os.environ.pop(var, None)

MAC = load_server("mac")
WIN = load_server("win")
BASE = {"mac": "http://Jasons-Mac-Mini.local:8765", "win": "http://DESKTOP-M1OAC0G.local:8765"}


class Runner:
    """Stands in for subprocess.run: records calls, returns a canned result."""

    def __init__(self):
        self.calls, self.returncode, self.stderr, self.raise_timeout = [], 0, "", False

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        if self.raise_timeout:
            raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
        return subprocess.CompletedProcess(cmd, self.returncode, "", self.stderr)


@pytest.fixture
def runner(monkeypatch):
    r = Runner()
    monkeypatch.setattr(subprocess, "run", r)
    return r


@pytest.fixture(params=["mac", "win"])
def server(request, runner):
    """(name, module, client) for each server; the client sends the real hostname
    as Host and comes from a typical LAN address."""
    mod = MAC if request.param == "mac" else WIN
    client = mod.app.test_client()
    client.environ_base["REMOTE_ADDR"] = "192.168.1.50"
    return request.param, mod, client


def auth():
    return {"X-Token": TOKEN}
