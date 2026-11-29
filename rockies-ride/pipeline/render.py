"""The render worker: renders the ride in 1-minute chunks with Movie Render
Queue (UnrealEditor-Cmd), saving progress after every frame, then assembles and
uploads the finished video.

    python -m pipeline.render preview      # 3 x 20 s at 1080p, with graphics + music
    python -m pipeline.render full         # the 40-minute 4K ride
    python -m pipeline.render 35           # the 35-minute ride (section 6 removed)

If it stops for any reason (pause, crash, power cut) just start it again: it
continues from the first missing frame.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from pipeline.common import (CHUNKS, FRAMES, IS_WINDOWS, OUTPUT, PLAN, STATE, ROOT, ffmpeg_bin, get_logger,
                             load_config, probe_frames, read_json, write_json)

log = get_logger("render")
STATE_FILE = STATE / "render_state.json"
PAUSE_FLAG = STATE / "pause.flag"
UE_SCRIPTS = ROOT / "unreal" / "RockiesRide" / "Content" / "Python"


# ---------------------------------------------------------------------------
# Work list
# ---------------------------------------------------------------------------
def preview_pieces(plan: dict, cfg) -> list[dict]:
    """Three 20-second moments: a flat section, a climb and the cool-down by the lake."""
    fps = plan["fps"]
    secs = plan["sections"]
    chosen = cfg["preview"].get("sections") or []
    if not chosen:
        pick = lambda pred: next((s["index"] for s in secs if pred(s) and s["index"] not in chosen), None)
        for pred in (lambda s: s["terrain"] == "flat" and s["kind"] != "warmup",
                     lambda s: s["terrain"] == "climb",
                     lambda s: s["terrain"] in ("lake", "descent")):
            i = pick(pred)
            if i:
                chosen.append(i)
        while len(chosen) < 3:
            chosen.append(next(s["index"] for s in secs if s["index"] not in chosen))
    dur = cfg["preview"]["seconds_per_section"]
    pieces = []
    for i in chosen[:3]:
        s = secs[i - 1]
        mid = (s["start"] + s["end"]) / 2
        rf0 = int(round((mid - dur / 2) * fps))
        pieces.append({"section": i, "ride_f0": rf0, "ride_f1": rf0 + int(dur * fps)})
    return pieces


def stretch_for(plan, rf0, rf1):
    for st in plan["stretches"]:
        if st["ride_frame_start"] <= rf0 and rf1 <= st["ride_frame_end"]:
            return st
    # piece crosses a fade: use the stretch holding most of it
    return max(plan["stretches"], key=lambda st: min(rf1, st["ride_frame_end"]) - max(rf0, st["ride_frame_start"]))


def build_chunks(mode: str, plan: dict, cfg) -> list[dict]:
    fps = plan["fps"]
    if mode == "preview":
        out = []
        for k, p in enumerate(preview_pieces(plan, cfg)):
            st = stretch_for(plan, p["ride_f0"], p["ride_f1"])
            lf0 = p["ride_f0"] - st["ride_frame_start"]
            out.append({"id": f"preview_{k + 1}_s{st['id']:02d}", "stretch": st["id"], "f0": lf0,
                        "f1": lf0 + (p["ride_f1"] - p["ride_f0"]), "ride_f0": p["ride_f0"], "section": p["section"],
                        "width": cfg["preview"]["width"], "height": cfg["preview"]["height"],
                        "temporal_samples": cfg["preview"]["temporal_samples"]})
        return out
    from pipeline.plan import ride_ranges
    need = ride_ranges(plan, "35" if mode == "35" else "40", cfg["ride"]["remove_for_35min"])
    step = cfg["render"]["chunk_seconds"] * fps
    out = []
    for st in plan["stretches"]:
        for c, lf0 in enumerate(range(0, st["frames"], step)):
            lf1 = min(st["frames"], lf0 + step)
            r0, r1 = st["ride_frame_start"] + lf0, st["ride_frame_start"] + lf1
            if not any(r0 < b and a < r1 for a, b in need):
                continue                                 # not needed for this version (35-min)
            out.append({"id": f"full_s{st['id']:02d}_c{c + 1:03d}", "stretch": st["id"], "f0": lf0, "f1": lf1,
                        "ride_f0": r0, "width": cfg["render"]["width"], "height": cfg["render"]["height"],
                        "temporal_samples": cfg["render"]["temporal_samples"]})
    out.sort(key=lambda c: c["ride_f0"])
    return out


# ---------------------------------------------------------------------------
# Unreal
# ---------------------------------------------------------------------------
def frame_files(chunk: dict) -> dict[int, Path]:
    d = FRAMES / chunk["id"]
    got = {}
    if d.exists():
        for p in d.glob("*.png"):
            m = re.search(r"\.(\d+)\.png$", p.name)
            if m and p.stat().st_size > 0:
                got[int(m.group(1))] = p
    return got


def first_missing(chunk: dict) -> int | None:
    got = frame_files(chunk)
    for f in range(chunk["f0"], chunk["f1"]):
        if f not in got:
            return f
    return None


def _popen(cmd, logfile: Path, env=None):
    kw = {}
    if IS_WINDOWS:
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    f = open(logfile, "a", encoding="utf-8", errors="replace")
    f.write("\n\n$ " + " ".join(cmd) + "\n")
    f.flush()
    return subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, env=env, **kw)


def _wait(proc, state: dict, label: str) -> int:
    state["ue_pid"] = proc.pid
    state["ue_step"] = label
    save_state(state)
    while proc.poll() is None:
        if PAUSE_FLAG.exists():
            kill_tree(proc.pid)
            proc.wait()
            return -999
        _update_progress(state)
        time.sleep(5)
    state["ue_pid"] = None
    save_state(state)
    return proc.returncode


def kill_tree(pid: int):
    try:
        import psutil
        p = psutil.Process(pid)
        for c in p.children(recursive=True):
            c.kill()
        p.kill()
    except Exception:  # noqa: BLE001
        try:
            if IS_WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
            else:
                os.killpg(pid, signal.SIGKILL)
        except Exception:  # noqa: BLE001
            pass


def render_chunk(chunk: dict, plan: dict, cfg, state: dict) -> bool:
    start = first_missing(chunk)
    if start is None:
        return True
    ue = cfg["unreal"]
    seq = f"/Game/Ride/Sequences/Stretch_{chunk['stretch']:02d}"
    job_dir = STATE / "jobs"
    job_dir.mkdir(exist_ok=True)
    job = job_dir / f"{chunk['id']}.json"
    result = job_dir / f"{chunk['id']}_result.json"
    result.unlink(missing_ok=True)
    write_json(job, {"sequence": seq, "map": ue["map"], "start": start, "end": chunk["f1"],
                     "width": chunk["width"], "height": chunk["height"],
                     "temporal_samples": chunk["temporal_samples"], "warmup": cfg["render"]["warmup_frames"],
                     "motion_blur": cfg["render"]["motion_blur_amount"],
                     "output_dir": str(FRAMES / chunk["id"]), "result": str(result)})
    env = dict(os.environ, RIDE_JOB=str(job))
    logf = STATE / "unreal.log"
    log.info("chunk %s: preparing frames %d-%d", chunk["id"], start, chunk["f1"] - 1)
    rc = _wait(_popen([ue["editor_cmd"], ue["project"], "-run=pythonscript",
                       f"-script={UE_SCRIPTS / 'render_setup.py'}", "-unattended", "-nosplash", "-nop4",
                       "-stdout", "-FullStdOutLogOutput"], logf, env), state, "preparing")
    if rc == -999:
        return False
    info = read_json(result)
    if not info or not info.get("ok"):
        raise RuntimeError(f"Unreal could not prepare the render job (see {logf})")
    log.info("chunk %s: rendering", chunk["id"])
    rc = _wait(_popen([ue["editor_cmd"], ue["project"], ue["map"], "-game",
                       f"-MoviePipelineConfig={info['manifest']}", "-windowed", "-resx=1280", "-resy=720",
                       "-unattended", "-nosplash", "-nosound", "-NoLoadingScreen", "-log", "-stdout",
                       "-FullStdOutLogOutput"], logf), state, "rendering")
    if rc == -999:
        return False
    missing = first_missing(chunk)
    if missing is not None:
        raise RuntimeError(f"Render stopped early at frame {missing} (Unreal exit code {rc}; see {logf}). "
                           "Press Resume to continue from there.")
    return True


def encode_chunk(chunk: dict, cfg) -> Path:
    """PNG frames -> high-quality 1-minute video, then delete the PNGs (saves ~30 GB per minute)."""
    out = CHUNKS / f"{chunk['id']}.mp4"
    if out.exists() and probe_frames(out) == chunk["f1"] - chunk["f0"]:
        return out
    files = frame_files(chunk)
    pattern = re.sub(r"\.\d+\.png$", ".%06d.png", files[chunk["f0"]].name)
    tmp = out.with_suffix(".part.mp4")
    subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-framerate", "30", "-start_number", str(chunk["f0"]),
                    "-i", str(FRAMES / chunk["id"] / pattern), "-frames:v", str(chunk["f1"] - chunk["f0"]),
                    "-c:v", "libx264", "-preset", "slow", "-crf", str(cfg["encode"]["intermediate_crf"]),
                    "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                    "-g", "60", str(tmp)], check=True)
    if probe_frames(tmp) != chunk["f1"] - chunk["f0"]:
        raise RuntimeError(f"Encoded chunk {chunk['id']} has the wrong number of frames")
    os.replace(tmp, out)
    for p in files.values():
        p.unlink(missing_ok=True)
    try:
        (FRAMES / chunk["id"]).rmdir()
    except OSError:
        pass
    return out


# ---------------------------------------------------------------------------
# State (read by the control panel)
# ---------------------------------------------------------------------------
def save_state(state: dict):
    state["updated"] = time.time()
    write_json(STATE_FILE, state)


def _update_progress(state: dict):
    done = 0
    for c in state["chunks"]:
        if c.get("done"):
            done += c["f1"] - c["f0"]
        elif c["id"] == state.get("current"):
            done += len(frame_files(c))
    state["frames_done"] = done
    hist = state.setdefault("history", [])
    hist.append([time.time(), done])
    del hist[:-60]
    save_state(state)


def latest_frame() -> Path | None:
    st = read_json(STATE_FILE, {})
    cur = st.get("current")
    if not cur:
        return None
    d = FRAMES / cur
    pngs = sorted(d.glob("*.png"), key=lambda p: p.stat().st_mtime) if d.exists() else []
    return pngs[-2] if len(pngs) > 1 else (pngs[-1] if pngs else None)   # -2: the newest may still be writing


def run(mode: str):
    cfg = load_config()
    plan = read_json(PLAN / "plan.json")
    if not plan:
        raise RuntimeError("No ride plan yet - press 'Prepare map data' first.")
    PAUSE_FLAG.unlink(missing_ok=True)
    old = read_json(STATE_FILE, {})
    chunks = build_chunks(mode, plan, cfg)
    if old.get("mode") == mode:                       # resume: keep what is already done
        done_ids = {c["id"] for c in old.get("chunks", []) if c.get("done")}
        for c in chunks:
            c["done"] = c["id"] in done_ids and (CHUNKS / f"{c['id']}.mp4").exists()
    state = {"mode": mode, "status": "rendering", "chunks": chunks, "fps": plan["fps"],
             "frames_total": sum(c["f1"] - c["f0"] for c in chunks), "frames_done": 0,
             "started": old.get("started") if old.get("mode") == mode else time.time(),
             "message": "", "pid": os.getpid()}
    # mark finished chunks found on disk (e.g. the 35-min ride reuses the 40-min render)
    for c in chunks:
        if not c.get("done") and (CHUNKS / f"{c['id']}.mp4").exists():
            c["done"] = probe_frames(CHUNKS / f"{c['id']}.mp4") == c["f1"] - c["f0"]
    _update_progress(state)
    try:
        for c in chunks:
            if c.get("done"):
                continue
            state["current"] = c["id"]
            state["message"] = f"Rendering stretch {c['stretch']} ({c['id']})"
            save_state(state)
            if not render_chunk(c, plan, cfg, state):
                _update_progress(state)
                state.update(status="paused", message="Paused. Press Resume to continue where it stopped.")
                save_state(state)
                return
            state["message"] = f"Saving minute {c['id']}"
            save_state(state)
            encode_chunk(c, cfg)
            c["done"] = True
            _update_progress(state)
        state.update(current=None, status="assembling", message="Adding graphics and music...")
        save_state(state)
        from pipeline import assemble
        outputs = assemble.preview(plan, cfg) if mode == "preview" else assemble.full(plan, cfg, "35" if mode == "35" else "40")
        state.update(status="uploading" if mode != "preview" else "done", outputs=[str(p) for p in outputs])
        save_state(state)
        if mode != "preview":
            from pipeline import cloud
            state["message"] = "Uploading to Google Drive..."
            save_state(state)
            cloud.publish(outputs, cfg, minutes=40 if mode != "35" else 35)
            state.update(status="done", message="Finished and uploaded to Google Drive.")
        else:
            state["message"] = "Preview ready."
        save_state(state)
        if cfg["panel"].get("shutdown_when_finished") and mode != "preview":
            shutdown_computer()
    except Exception as e:  # noqa: BLE001
        log.exception("render failed")
        state.update(status="error", message=str(e))
        save_state(state)
        raise


def shutdown_computer():
    log.info("Switching the computer off (shutdown_when_finished = true)")
    if IS_WINDOWS:
        subprocess.run(["shutdown", "/s", "/t", "60", "/c", "Rockies Ride finished - shutting down"])
    else:
        subprocess.run(["sudo", "shutdown", "-h", "+1"])


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "preview")
