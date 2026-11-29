"""Shared paths, settings and small helpers used by every pipeline step."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"            # everything generated (safe to delete and rebuild)
DATA = BUILD / "data"             # downloaded DEM + OpenStreetMap
TERRAIN = BUILD / "terrain"       # heightmaps / masks for Unreal
PLAN = BUILD / "plan"             # ride plan + camera paths
FRAMES = BUILD / "frames"         # Movie Render Queue output (temporary)
CHUNKS = BUILD / "chunks"         # 1-minute encoded pieces
AUDIO = BUILD / "audio"
OUTPUT = ROOT / "output"          # finished videos
STATE = BUILD / "state"           # progress / pause flags / logs
SECRETS = ROOT / "secrets"        # Google sign-in files (never share these)
RIDES_DB = ROOT / "rides.json"

for _d in (BUILD, DATA, TERRAIN, PLAN, FRAMES, CHUNKS, AUDIO, OUTPUT, STATE, SECRETS):
    _d.mkdir(parents=True, exist_ok=True)

IS_WINDOWS = os.name == "nt"


def load_config() -> dict:
    with open(ROOT / "config.toml", "rb") as f:
        cfg = tomllib.load(f)
    # Relative Unreal project path -> absolute
    if os.environ.get("RIDE_UNREAL_CMD"):            # testing hook (scripts/fake_unreal.py)
        cfg["unreal"]["editor_cmd"] = os.environ["RIDE_UNREAL_CMD"]
    proj = Path(cfg["unreal"]["project"])
    if not proj.is_absolute():
        cfg["unreal"]["project"] = str(ROOT / proj)
    return cfg


def get_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s  %(name)s  %(message)s", "%H:%M:%S")
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(fmt)
        log.addHandler(h)
        fh = logging.FileHandler(STATE / "pipeline.log", encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    return log


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)          # atomic: a crash never leaves a half-written file


def read_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("FFmpeg was not found. Install it (see README, step 4) and restart.")
    return exe


def ffprobe_bin() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe was not found (it comes with FFmpeg).")
    return exe


def run(cmd: list[str], log: logging.Logger | None = None, **kw) -> subprocess.CompletedProcess:
    if log:
        log.info("$ %s", " ".join(str(c) for c in cmd)[:600])
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True).stdout.strip()
    return float(out)


def probe_frames(path: Path) -> int:
    out = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True).stdout.strip()
    return int(out.split(",")[0])


def human_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


class Timer:
    def __enter__(self):
        self.t0 = time.time()
        return self

    def __exit__(self, *a):
        self.elapsed = time.time() - self.t0
