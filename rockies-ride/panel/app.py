"""Rockies Ride control panel - open it in Safari on your iPad.

Start it with  start_panel.bat  (Windows) or  python -m panel.app
It listens only on this computer (127.0.0.1); Tailscale makes it reachable from
your iPad anywhere with  tailscale serve --bg 8765  (README step 6).
"""
from __future__ import annotations

import hashlib
import hmac
import io
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import adapter  # noqa: E402
from pipeline import cloud  # noqa: E402
from pipeline.common import (OUTPUT, PLAN, STATE, TERRAIN, IS_WINDOWS, human_time, load_config,  # noqa: E402
                             read_json, write_json)
from pipeline.render import PAUSE_FLAG, STATE_FILE, latest_frame  # noqa: E402

app = FastAPI(title="Rockies Ride", docs_url=None, redoc_url=None)
STATIC = Path(__file__).resolve().parent / "static"
KEY_FILE = STATE / "panel_secret.key"
if not KEY_FILE.exists():
    KEY_FILE.write_text(secrets.token_hex(32))
KEY = KEY_FILE.read_text().strip().encode()
COOKIE = "rr_session"
YT_STATE = STATE / "youtube_state.json"


# ---------------------------------------------------------------------------
# Password
# ---------------------------------------------------------------------------
def _token() -> str:
    pw = load_config()["panel"]["password"]
    return hmac.new(KEY, pw.encode(), hashlib.sha256).hexdigest()


def _authed(req: Request) -> bool:
    return hmac.compare_digest(req.cookies.get(COOKIE, ""), _token())


_FAILS: dict[str, list[float]] = {}


@app.middleware("http")
async def guard(req: Request, call_next):
    if req.url.path in ("/login", "/manifest.webmanifest", "/icon.png") or _authed(req):
        return await call_next(req)
    if req.url.path.startswith("/api/"):
        return JSONResponse({"error": "login"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(err: str = ""):
    msg = "<p class='err'>Wrong password</p>" if err else ""
    return f"""<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1">
<title>Rockies Ride</title><style>body{{font:20px -apple-system,sans-serif;background:#10161c;color:#eef;
display:flex;align-items:center;justify-content:center;height:100vh;margin:0}}form{{display:flex;flex-direction:column;gap:16px;width:320px}}
input,button{{font-size:22px;padding:16px;border-radius:14px;border:0}}button{{background:#2f8f6f;color:#fff}}.err{{color:#f88}}</style>
</head><body><form method=post action=/login><h2>Rockies Ride</h2>{msg}
<input type=password name=password placeholder=Password autofocus autocomplete=current-password>
<button>Open control panel</button></form></body></html>"""


@app.post("/login")
def login(request: Request, password: str = Form(...)):
    ip = request.client.host if request.client else "?"
    recent = [t for t in _FAILS.get(ip, []) if time.time() - t < 600]
    if len(recent) >= 8:
        return HTMLResponse("Too many tries - wait 10 minutes.", status_code=429)
    if not hmac.compare_digest(password, load_config()["panel"]["password"]):
        _FAILS[ip] = recent + [time.time()]
        time.sleep(1)
        return RedirectResponse("/login?err=1", status_code=303)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie(COOKIE, _token(), max_age=90 * 24 * 3600, httponly=True, samesite="strict",
                 secure=request.url.scheme == "https")
    return r


# ---------------------------------------------------------------------------
# Background jobs
# ---------------------------------------------------------------------------
def _spawn(args: list[str], logname: str) -> int:
    kw = {}
    if IS_WINDOWS:
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    f = open(STATE / logname, "a", encoding="utf-8")
    p = subprocess.Popen([sys.executable, *args], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, **kw)
    return p.pid


def _alive(pid) -> bool:
    if not pid:
        return False
    try:
        import psutil
        return psutil.pid_exists(int(pid)) and psutil.Process(int(pid)).status() != psutil.STATUS_ZOMBIE
    except Exception:  # noqa: BLE001
        return False


def _worker_running() -> bool:
    st = read_json(STATE_FILE, {})
    return st.get("status") in ("rendering", "assembling", "uploading", "starting") and _alive(st.get("pid"))


@app.post("/api/render/{mode}")
def start_render(mode: str):
    if mode not in ("preview", "full", "35"):
        return JSONResponse({"error": "unknown mode"}, status_code=400)
    if _worker_running():
        return {"ok": False, "message": "A render is already running."}
    if not (PLAN / "plan.json").exists():
        return {"ok": False, "message": "Press 'Prepare map data' first."}
    st = read_json(STATE_FILE, {})
    if st.get("mode") != mode:
        st = {}
    st.update(mode=mode, status="starting", message="Starting Unreal...", pid=None)
    write_json(STATE_FILE, st)
    pid = _spawn(["-m", "pipeline.render", mode], "worker.log")
    st["pid"] = pid
    write_json(STATE_FILE, st)
    return {"ok": True}


@app.post("/api/pause")
def pause():
    PAUSE_FLAG.write_text("pause")
    return {"ok": True, "message": "Pausing... (the minute in progress keeps every finished frame)"}


@app.post("/api/resume")
def resume():
    st = read_json(STATE_FILE, {})
    if not st.get("mode"):
        return {"ok": False, "message": "Nothing to resume."}
    return start_render(st["mode"])


@app.post("/api/prepare")
def prepare():
    ps = read_json(STATE / "prepare_state.json", {})
    if ps.get("status") == "running" and _alive(ps.get("pid")):
        return {"ok": False, "message": "Already preparing."}
    pid = _spawn(["-m", "pipeline.prepare"], "prepare.log")
    write_json(STATE / "prepare_state.json", {"status": "running", "step": "0/6", "message": "Starting...", "pid": pid})
    return {"ok": True}


@app.post("/api/extract")
async def extract(notebook: UploadFile | None = File(None)):
    """Upload RideBuilder.ipynb from the iPad (or use the one in the rockies-ride folder)."""
    nb = ROOT / "RideBuilder.ipynb"
    if notebook is not None and notebook.filename:
        nb.write_bytes(await notebook.read())
    if not nb.exists():
        return {"ok": False, "message": "Choose RideBuilder.ipynb first."}
    p = subprocess.run([sys.executable, "-m", "engine.extract_notebook", str(nb)], cwd=ROOT,
                       capture_output=True, text=True)
    return {"ok": p.returncode == 0, "message": (p.stdout + p.stderr)[-4000:]}


@app.post("/api/youtube/{idx}")
def youtube(idx: int):
    def job():
        write_json(YT_STATE, {"status": "uploading", "ride": idx})
        try:
            res = cloud.youtube_upload(idx)
            write_json(YT_STATE, {"status": "done", "ride": idx, **res})
        except Exception as e:  # noqa: BLE001
            write_json(YT_STATE, {"status": "error", "ride": idx, "message": str(e)})
    threading.Thread(target=job, daemon=True).start()
    return {"ok": True, "message": "Uploading to YouTube in the background..."}


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------
@app.get("/api/status")
def status():
    st = read_json(STATE_FILE, {})
    fps = st.get("fps", 30)
    done, total = st.get("frames_done", 0), st.get("frames_total", 0)
    hist = st.get("history", [])
    rate = 0.0
    if len(hist) >= 2 and hist[-1][0] > hist[0][0]:
        rate = (hist[-1][1] - hist[0][1]) / (hist[-1][0] - hist[0][0])       # frames per second
    left = (total - done) / rate if rate > 0 else None
    running = _worker_running()
    if st.get("status") in ("rendering", "assembling", "uploading", "starting") and not running:
        st["status"] = "stopped"
        st["message"] = "The render stopped (computer restarted?). Press Resume to continue."
    plan = read_json(PLAN / "plan.json", {})
    rides = cloud.rides()
    for i, r in enumerate(rides):
        r["index"] = i
    return {
        "status": st.get("status", "idle"), "mode": st.get("mode"), "message": st.get("message", ""),
        "minutes_done": round(done / fps / 60, 1), "minutes_total": round(total / fps / 60, 1),
        "percent": round(100 * done / total, 1) if total else 0,
        "time_left": human_time(left) if left else ("" if not running else "estimating..."),
        "has_frame": latest_frame() is not None, "running": running,
        "paused_requested": PAUSE_FLAG.exists(),
        "engine": adapter.engine_source(),
        "google": cloud.connected(),
        "prepare": read_json(STATE / "prepare_state.json", {}),
        "plan": {"stretches": plan.get("stretches", []), "sections": plan.get("sections", [])} if plan else None,
        "has_map": (PLAN / "route_map.png").exists(),
        "has_checklist": (TERRAIN / "LANDSCAPE_IMPORT_CHECKLIST.md").exists(),
        "preview": (OUTPUT / "preview_1080p.mp4").exists(),
        "rides": rides, "youtube": read_json(YT_STATE, {}),
    }


_THUMB = {"key": None, "data": b""}


@app.get("/latest.jpg")
def latest():
    p = latest_frame()
    if not p:
        return Response(status_code=404)
    key = (str(p), p.stat().st_mtime)
    if _THUMB["key"] != key:
        from PIL import Image
        im = Image.open(p).convert("RGB")
        im.thumbnail((1280, 720))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        _THUMB.update(key=key, data=buf.getvalue())
    return Response(_THUMB["data"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/route_map.png")
def route_map():
    return FileResponse(PLAN / "route_map.png")


@app.get("/checklist", response_class=HTMLResponse)
def checklist():
    md = (TERRAIN / "LANDSCAPE_IMPORT_CHECKLIST.md").read_text(encoding="utf-8")
    rows = [l for l in md.splitlines() if l.startswith("| ") and not l.startswith("| Name")]
    head = "".join(f"<p>{l}</p>" for l in md.splitlines()[2:9] if l and not l.startswith("|"))
    table = "".join("<tr>" + "".join(f"<td>{c.strip()}</td>" for c in r.strip("|").split("|")) + "</tr>" for r in rows)
    return f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Checklist</title>
<style>body{{font:17px -apple-system,sans-serif;background:#10161c;color:#eef;padding:16px}}table{{border-collapse:collapse}}
td,th{{border:1px solid #445;padding:6px 8px}}</style><h2>Landscape import checklist</h2>{head}
<table><tr><th>Name</th><th>File</th><th>Resolution</th><th>Loc X</th><th>Loc Y</th><th>Loc Z</th><th>Scale X</th><th>Scale Y</th><th>Scale Z</th></tr>{table}</table>"""


@app.get("/preview.mp4")
def preview_file():
    return FileResponse(OUTPUT / "preview_1080p.mp4", media_type="video/mp4")


@app.get("/download/{idx}/{kind}")
def download(idx: int, kind: str):
    rides = cloud.rides()
    f = rides[idx]["files"].get(kind)
    if not f:
        return Response(status_code=404)
    local = Path(f["local"])
    if local.exists():
        # Safari saves this to the Files app (Downloads)
        return FileResponse(local, media_type="video/mp4", filename=local.name)
    if f.get("drive", {}).get("download"):
        return RedirectResponse(f["drive"]["download"])
    return Response("File not found on this computer or Google Drive.", status_code=404)


@app.get("/api/log")
def logtail():
    p = STATE / "pipeline.log"
    return {"log": p.read_text(encoding="utf-8", errors="replace")[-6000:] if p.exists() else ""}


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse({"name": "Rockies Ride", "short_name": "Ride", "display": "standalone",
                         "background_color": "#10161c", "theme_color": "#10161c", "start_url": "/"})


def main():
    import uvicorn
    cfg = load_config()
    if cfg["panel"]["password"] == "change-me":
        print("\n!! Please change the password in config.toml ([panel] password) !!\n")
    uvicorn.run(app, host="127.0.0.1", port=int(cfg["panel"]["port"]), log_level="warning")


if __name__ == "__main__":
    main()
