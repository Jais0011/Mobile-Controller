"""Load server-<name>/server.py as a module (both files are called server.py)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_server(name: str):
    path = ROOT / f"server-{name}" / "server.py"
    spec = importlib.util.spec_from_file_location(f"server_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod
