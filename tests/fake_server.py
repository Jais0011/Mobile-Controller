"""Run a real server with commands faked: each action's argv is appended to a
log file as JSON instead of being executed.

    python tests/fake_server.py <mac|win> <log file> [web dir]

Host/port/token come from the usual MC_* env vars. Used by test_e2e.py; also
handy for trying the dashboard by hand without locking or muting anything.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from loader import load_server  # noqa: E402

name, log = sys.argv[1], Path(sys.argv[2])


def fake_run(cmd, **kwargs):
    with log.open("a") as f:
        f.write(json.dumps(cmd) + "\n")
    return subprocess.CompletedProcess(cmd, 0, "", "")


subprocess.run = fake_run
mod = load_server(name)
if len(sys.argv) > 3:
    mod.WEB_DIR = Path(sys.argv[3])
mod.app.run(host=mod.HOST, port=mod.PORT)
