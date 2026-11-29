"""Google Drive upload (folder "Ride Videos"), upload checks, the list of
finished rides, and the optional unlisted YouTube upload.

One-time sign-in: run  python scripts/connect_google.py  on the render computer
(README step 5). It saves secrets/google_token.json; nothing else is needed later.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import time
from pathlib import Path

from pipeline.common import RIDES_DB, SECRETS, get_logger, load_config, probe_duration, read_json, write_json

log = get_logger("cloud")
SCOPES = ["https://www.googleapis.com/auth/drive.file",          # only files this app creates
          "https://www.googleapis.com/auth/youtube.upload"]
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "google_token.json"
CHUNK = 64 * 1024 * 1024


def connected() -> bool:
    return TOKEN.exists()


def credentials(interactive: bool = False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("Google is not connected yet. On the render computer run: scripts\\connect_google.bat")
        from google_auth_oauthlib.flow import InstalledAppFlow
        if not CLIENT.exists():
            raise RuntimeError(f"Put the Google sign-in file at {CLIENT} first (README step 5).")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
        TOKEN.write_text(creds.to_json())
    return creds


def _drive():
    from googleapiclient.discovery import build
    return build("drive", "v3", credentials=credentials(), cache_discovery=False)


def _folder_id(drive, name: str) -> str:
    q = (f"name = '{name}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false")
    res = drive.files().list(q=q, fields="files(id,name)", spaces="drive").execute().get("files", [])
    if res:
        return res[0]["id"]
    f = drive.files().create(body={"name": name, "mimeType": "application/vnd.google-apps.folder"},
                             fields="id").execute()
    return f["id"]


def md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while b := f.read(8 * 1024 * 1024):
            h.update(b)
    return h.hexdigest()


def upload_file(path: Path, folder: str, progress=None) -> dict:
    """Resumable upload with retries, then confirm size and checksum match."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    drive = _drive()
    fid = _folder_id(drive, folder)
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    req = drive.files().create(body={"name": path.name, "parents": [fid]}, media_body=media,
                               fields="id,size,md5Checksum,webViewLink,webContentLink")
    resp, tries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            tries = 0
            if status and progress:
                progress(status.progress())
        except (HttpError, OSError, TimeoutError) as e:
            if isinstance(e, HttpError) and e.resp.status not in (408, 429, 500, 502, 503, 504):
                raise
            tries += 1
            if tries > 8:
                raise
            wait = min(300, 5 * 2 ** tries)
            log.info("upload hiccup (%s), retrying in %d s", e, wait)
            time.sleep(wait)
    local_size, local_md5 = path.stat().st_size, md5(path)
    meta = drive.files().get(fileId=resp["id"], fields="id,size,md5Checksum,webViewLink,webContentLink").execute()
    ok = int(meta.get("size", -1)) == local_size and meta.get("md5Checksum") == local_md5
    log.info("Drive %s: %s (%d bytes, checksum %s)", "confirmed" if ok else "MISMATCH", path.name, local_size,
             "matches" if ok else "differs")
    if not ok:
        raise RuntimeError(f"Google Drive copy of {path.name} does not match the local file - local copy kept.")
    return {"id": meta["id"], "size": local_size, "md5": local_md5, "view": meta.get("webViewLink"),
            "download": meta.get("webContentLink")}


# ---------------------------------------------------------------------------
# Ride list
# ---------------------------------------------------------------------------
def rides() -> list[dict]:
    return read_json(RIDES_DB, [])


def save_rides(lst):
    write_json(RIDES_DB, lst)


def publish(paths: list[Path], cfg=None, minutes: int = 40) -> dict:
    """Upload the 4K + 1080p files, record the ride, and (optionally) delete local copies."""
    cfg = cfg or load_config()
    paths = [Path(p) for p in paths]
    ride = {"name": f"Icefields Parkway - {minutes} min", "minutes": minutes,
            "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "files": {}, "youtube": None}
    for p in paths:
        kind = "4k" if "_4k" in p.name else "1080p"
        entry = {"name": p.name, "local": str(p), "seconds": round(probe_duration(p), 1), "size": p.stat().st_size}
        ride["files"][kind] = entry
    lst = rides()
    lst.insert(0, ride)
    save_rides(lst)
    if not connected():
        log.info("Google Drive not connected - videos kept on this computer only")
        return ride
    for kind, entry in ride["files"].items():
        info = upload_file(Path(entry["local"]), cfg["drive"]["folder_name"])
        entry["drive"] = info
        save_rides(lst)
    if cfg["drive"].get("delete_local_after_upload"):
        for entry in ride["files"].values():
            if entry.get("drive") and entry["drive"]["size"] == entry["size"]:
                Path(entry["local"]).unlink(missing_ok=True)
                entry["local_deleted"] = True
        save_rides(lst)
    return ride


# ---------------------------------------------------------------------------
# YouTube (optional backup way to play from the cloud)
# ---------------------------------------------------------------------------
def youtube_upload(ride_index: int, cfg=None) -> dict:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
    cfg = cfg or load_config()
    lst = rides()
    ride = lst[ride_index]
    f = ride["files"].get("4k") or ride["files"].get("1080p")
    path = Path(f["local"])
    if not path.exists():                              # local copy deleted: fetch it back from Drive
        from pipeline.common import OUTPUT
        path = OUTPUT / f["name"]
        req = _drive().files().get_media(fileId=f["drive"]["id"])
        with open(path, "wb") as fh:
            dl = MediaIoBaseDownload(fh, req, chunksize=CHUNK)
            done = False
            while not done:
                _, done = dl.next_chunk()
    yt = build("youtube", "v3", credentials=credentials(), cache_discovery=False)
    body = {"snippet": {"title": ride["name"] + " - indoor cycling ride", "categoryId": "17",
                        "description": "Indoor cycling ride along the Icefields Parkway, Canadian Rockies. "
                                       "Terrain: Copernicus DEM. Road: © OpenStreetMap contributors."},
            "status": {"privacyStatus": cfg["youtube"]["privacy"], "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(path), chunksize=CHUNK, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    ride["youtube"] = {"id": resp["id"], "url": f"https://youtu.be/{resp['id']}",
                       "privacy": resp.get("status", {}).get("privacyStatus")}
    save_rides(lst)
    if ride["youtube"]["privacy"] != cfg["youtube"]["privacy"]:
        log.info("YouTube set this video to %s (new Google projects are limited to private until verified). "
                 "Change it to Unlisted in the YouTube Studio app.", ride["youtube"]["privacy"])
    return ride["youtube"]
