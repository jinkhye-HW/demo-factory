"""Paths and secrets shared by the competition agents. Secrets live in ../.env (chmod 600), never in code."""
import os
from pathlib import Path

COMP = Path(__file__).resolve().parent.parent          # usecase/competition
ROOT = COMP.parent.parent                               # /root/openjiuwen
DATA = ROOT / "agent-data-bundle" / "data"


def load():
    for line in (COMP / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    return os.environ


def get(key):
    load()
    return os.environ[key]
