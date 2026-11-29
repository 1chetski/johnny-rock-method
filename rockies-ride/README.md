# Rockies Ride: Icefields Parkway indoor-cycling video

This project makes a 40-minute, 4K (3840×2160, 30 fps), photorealistic first-person ride along the real Icefields Parkway (Highway 93 North, Lake Louise to the Columbia Icefield). It renders in Unreal Engine 5, uses your own RideBuilder graphics and funk music, uploads the finished video to Google Drive, and you control all of it from Safari on your iPad.

```
 iPad (Safari) ──Tailscale──▶ control panel (this computer) ──▶ Unreal Engine 5 (Movie Render Queue, 1-min chunks)
                                     │                                   │
                                     │◀───────── FFmpeg + RideBuilder ◀──┘  (bar, countdown, NEXT:, funk at −14 LUFS)
                                     └──▶ Google Drive "Ride Videos" ──▶ iPad Drive app (offline) ──▶ HDMI / AirPlay
```

## What you need

| | Option A: your own PC | Option B: rented cloud GPU |
|---|---|---|
| Computer | Windows 10/11, NVIDIA RTX 4070 or better, 32 GB RAM, 300 GB free SSD | AWS Windows `g5.2xlarge` (NVIDIA A10G), switched off when not rendering |
| Setup guide | [docs/SETUP_WINDOWS_PC.md](docs/SETUP_WINDOWS_PC.md) | [docs/SETUP_CLOUD_GPU.md](docs/SETUP_CLOUD_GPU.md) |
| Cost | electricity | about US$1.50–2.50 per hour while on, plus about US$25/month storage (check the current AWS price) |

**How long a render takes:** expect about **1 to 2 seconds per 4K frame** on an RTX 4070 with the default 8 anti-aliasing samples. That makes a full 40-minute ride (72,000 frames) roughly **20 to 40 hours**. You can pause it at any time. The preview takes about 30 to 60 minutes. To make it faster, set `temporal_samples = 4` in `config.toml`. For the cleanest result, set it to 16 (which roughly doubles the time).

---

## Step by step

Do steps 1 to 9 once. After that, all you need are steps 10 and 11.

### 1. Install Unreal Engine
1. Download the **Epic Games Launcher** from https://store.epicgames.com/download and sign in (a free account is fine).
2. Click **Unreal Engine → Library → +** and install **5.5** (any version from 5.4 up works).
3. While it installs, click the arrow next to the version → **Options** and make sure **Editor symbols** is *not* ticked. It isn't needed and saves 60 GB.

### 2. Get the Megascans assets from Fab
In the Epic Games Launcher, open **Fab** (or go to https://fab.com), sign in, and add these to your library. Use **Megascans** items marked *free for Unreal* (check the licence shown on each one):

| What | Search Fab for | Notes |
|---|---|---|
| Rock cliffs | `megascans limestone cliff` / `rock cliff` | grey Rockies limestone |
| Scree | `megascans scree` / `rocky ground` | |
| Alpine meadow | `megascans alpine grass ground` / `meadow` | |
| Forest floor | `megascans forest floor` / `pine needles` | |
| Asphalt | `megascans asphalt road` | |
| Gravel | `megascans gravel` | road shoulders and lake shores |
| Snow and ice | `megascans snow` / `glacier ice` | |
| Spruce | `megascans spruce` (Norway spruce is the closest to Engelmann spruce) | 3D plant |
| Pine | `megascans pine` (Scots pine is the closest to lodgepole pine) | 3D plant |
| Grass | `megascans wild grass` | 3D plant |
| Flowers (optional) | `megascans wildflower` | 3D plant |
| Birds (optional) | any flying bird skeletal mesh | a few distant birds |

You add them to the project in step 7. You don't need to choose them exactly: the setup script finds them by name, and you can change its choices in `assets.json`.

### 3. Install Python
1. Download **Python 3.12** from https://www.python.org/downloads/windows/.
2. When the installer opens, **tick "Add python.exe to PATH"**, then click *Install Now*.

### 4. Install FFmpeg
1. Open **Start → Terminal** and type: `winget install Gyan.FFmpeg`
2. Close the Terminal and open it again, then type `ffmpeg -version`. If text appears, FFmpeg is installed.

### 5. Put this folder on the computer and connect Google Drive
1. Copy the `rockies-ride` folder to `C:\rockies-ride`. Use a short path: Unreal dislikes long ones.
2. Double-click **`install.bat`**. It sets up the Python parts and takes a few minutes.
3. Open `config.toml` in Notepad and change `password = 'change-me'` to your own password. Check that `editor_cmd` points to the Unreal version you installed (`UE_5.5` or `UE_5.6`, and so on).
4. **Google Drive sign-in (once):**
   1. Go to https://console.cloud.google.com and create a project called "Rockies Ride".
   2. Go to **APIs & Services → Library** and enable **Google Drive API** and **YouTube Data API v3**.
   3. Go to **APIs & Services → OAuth consent screen**: choose *External*, enter an app name, add your Gmail address as a **Test user**, then save.
   4. Go to **APIs & Services → Credentials → Create credentials → OAuth client ID → Desktop app**. Click **Download JSON** and save the file as `C:\rockies-ride\secrets\client_secret.json`.
   5. Double-click **`connect_google.bat`**. A browser opens: sign in, then allow access. You only do this once. ("Google hasn't verified this app" is expected for your own private app: click *Continue*.)

   The app can only see the files it creates itself (the `drive.file` permission). It never sees the rest of your Drive.

### 6. Set up Tailscale (iPad access from anywhere)
1. Install **Tailscale** on this computer (https://tailscale.com/download) and on your **iPad** (App Store). Sign in to both with the **same** account. It's free.
2. On the computer, open Terminal and run, once:
   ```
   tailscale serve --bg 8765
   ```
   It prints an address like `https://rockies-pc.tail1234.ts.net`. That is your control-panel address.
3. Double-click **`start_panel.bat`** to start the panel. To start it automatically, double-click `install_autostart.bat` once.
4. On the iPad, with Tailscale switched on, open that address in **Safari** and log in with your password. Tap **Share → Add to Home Screen** to get a one-tap icon.

Only devices signed in to your Tailscale account can reach the panel, and it also asks for your password. It isn't on the public internet.

### 7. Add your RideBuilder engine and prepare the map
On the iPad, open the panel and go to **Setup**:
1. **Choose RideBuilder.ipynb**, then tap **Extract my RideBuilder notebook**. This copies `funk.py`, `sections.py` and `ridebuilder.py` out of the notebook unchanged (into `engine/user/`). The pop-up lists your 10 sections. Check that the names, times and kinds look right.
   *If it can't tell which cell is which:* open the notebook in Jupyter, make the first line of each cell `# funk.py`, `# sections.py` or `# ridebuilder.py`, save, and try again.
2. Tap **Prepare map data**. In about 10 to 20 minutes it:
   - downloads the real 30 m elevation data (Copernicus DEM),
   - downloads Highway 93 North, lakes, rivers and glaciers from OpenStreetMap,
   - picks real stretches of road to match your class: a flat valley for the warm-up, flats, tempo and sprints, a real sustained climb (it searches the whole road, and the Big Bend climb to Sunwapta Pass is the steepest long one), a real descent, and a lakeside stretch for the cool-down. A map and table show what it picked.
   - creates the Unreal landscapes at true scale, the snow/rock/forest masks (by real altitude and slope), and the road, guard-rail and forest layout.

   If you don't like a choice, you can pin a stretch yourself in `config.toml`, for example:
   ```
   [stretch_overrides]
   5 = { start_km = 96.5, direction = "north" }   # section 5's stretch starts at road km 96.5
   ```
   Then run `python -m pipeline.prepare --replan` and redo steps 8 to 9.

### 8. Build the level in Unreal
1. Double-click `C:\rockies-ride\unreal\RockiesRide\RockiesRide.uproject`. If asked which engine version to use, pick yours. The first launch compiles shaders, which can take 20 to 40 minutes.
2. **Add your Fab assets.** Open **Window → Fab** (or the Fab button in the toolbar), go to *My Library*, and click **Add to Project** for each asset from step 2.
3. **Tools → Execute Python Script…** → choose `Content\Python\step1_setup.py`. This finds your assets (writing `assets.json`), imports the terrain masks, and builds the landscape, road and guard-rail materials.
4. **Import the landscapes.** Open the panel's **"Landscape import numbers for Unreal"** link (on a second screen or the iPad). For each row:
   **Selection Mode (top left) → Landscape → Manage → New → Import from File**, then pick the height file from `C:\rockies-ride\build\terrain\`. Set **Section Size 63×63**, **Sections Per Component 2×2**, **Number of Components 32×32**, type in **Location** and **Scale** from the table, then click **Import**. There are about 6 to 10 rows, and each takes a minute.
5. **Tools → Execute Python Script…** → `Content\Python\step2_build.py`. This places each landscape exactly and builds the sky, sun, clouds, haze, road, guard rails, turquoise lakes and rivers, the PCG forest, wind, birds, and the camera sequences. It takes about 10 to 30 minutes and says *Everything built* at the end.
6. Click around the level to check it. **Window → Cinematics → Sequencer** lets you scrub `Stretch_01`. **File → Save All**, then close Unreal. Unreal must be closed while rendering.

### 9. Render the preview
On the iPad, tap **Render preview**. Within about an hour you get 60 seconds of video (20 seconds from three different sections at 1080p) with the graphics and music. It plays right in the panel. Check:
- the road, lighting and trees look right,
- the bar, section name, countdown and "NEXT:" warnings look like your RideBuilder videos,
- the music level matches your other rides.

To try a different look, change the materials or lighting in Unreal, save, and render the preview again.

### 10. Render the full ride
Tap **Render full 40-min ride** (or **Render 35-min ride**, which is the same ride with section 6 removed and a smooth fade across the cut).
- The progress bar shows minutes done, time left, and a still of the latest frame.
- **Pause** stops right away and keeps every finished frame. **Resume** carries on from the next missing frame, even after a crash or a restart.
- When it finishes, the panel joins the minutes, adds your graphics and the funk at −14 LUFS, and exports:
  - `output/rockies_ride_40min_4k.mp4`: H.264 High, about 16 Mbps, AAC 256 kbps, fast-start, keyframe every 2 s
  - `output/rockies_ride_40min_1080p.mp4`
- Both files are uploaded to **Google Drive → Ride Videos**, and the upload is confirmed (file size and checksum must match). Only then are local copies deleted, and only if you set `delete_local_after_upload = true`.
- The ride appears under **Finished rides** with **Open in Google Drive**, **Download to iPad** and **Upload as unlisted YouTube video** buttons.

If you render the 35-minute version after the 40-minute one, it reuses the finished render and only re-does the graphics and music, so it takes minutes, not hours.

### 11. Play it in class (no buffering)
The most reliable way:
1. **Before class**, at home: open the **Google Drive app** on the iPad, go to **Ride Videos**, tap **⋯** on the ride, then **Make available offline**. Wait for the offline tick. (Use the 1080p file for an HD screen, or the 4K file for a 4K TV or projector.)
2. In class, play it from the Drive app. It plays from the iPad's storage, so the gym Wi-Fi doesn't matter.
3. Send it to the big screen with **HDMI** (Apple USB-C or Lightning Digital AV Adapter; this is the most reliable) or **AirPlay** (Control Centre → Screen Mirroring).
4. Turn on Do Not Disturb, and set Settings → Display → Auto-Lock → Never.

**Backup:** the **Upload as unlisted YouTube video** button. YouTube streams 4K and adjusts the quality to the Wi-Fi speed. Google limits uploads from new, unverified projects to *Private*. If the panel shows "private", open the **YouTube Studio** app → the video → **Visibility → Unlisted**.

---

## How the video is made realistic
- **Real place, true scale:** a 30 m Copernicus DEM covers ~120 km around the Parkway. Next to the road, 8 km tiles at 2 m add natural fine detail, more on rock and less on valley floors. The road bed, cuttings, embankments and lake beds are carved in, so nothing floats.
- **Real road:** Highway 93 North from OpenStreetMap, gently smoothed. The road height profile is limited to a 10 % grade. It has two 3.65 m lanes, a dashed yellow centre line (3 m line, 6 m gap), white edge lines, gravel shoulders, and steel guard rails where the ground drops away steeply.
- **Light:** Lumen global illumination and reflections (hardware ray tracing on RTX), Sky Atmosphere with real sun angles for 18 July (the sun moves from about 9:30 to 11:30 over the ride), volumetric clouds over the peaks, light height fog, and haze in the distance.
- **Nature:** the forest is placed by the PCG framework. Density comes from real altitude and slope: lodgepole pine low in the valleys, spruce higher up, thinning above ~2,250 m and gone by ~2,400 m. There's bare rock on cliffs, snow above ~2,500 m (more on north faces), glaciers from OpenStreetMap outlines, turquoise glacial lakes (Water plugin), alpine grass with wind, and a few distant birds.
- **Camera:** a 24 mm lens on a full-frame sensor, f/8, natural auto exposure within a narrow daylight range, very light real motion blur, 8 anti-aliasing samples per frame, and no lens flares, chromatic aberration or grain.
- **No motion sickness:** the eye is 1.6 m above the road in the middle of the right lane, looking 25 m ahead. Heading and pitch are heavily smoothed (the steepest turn is reported per stretch in `build/plan/plan.json`). The horizon is always level, with no roll and no shake, and only a 0.5 cm, 4-second bob.
- **Speed follows effort:** ~30 km/h on flats, 13.5 km/h on climbs (16 km/h in climb sprints), 40 km/h on descents, 38 km/h in SPRINT and 24 km/h in EASY, with every change eased over about 4 seconds. Edit these in `config.toml`.

## Folder map
| Path | What |
|---|---|
| `config.toml` | all settings (password, Unreal path, speeds, quality, Drive folder) |
| `engine/` | `extract_notebook.py`, `adapter.py` (calls your RideBuilder code), `hooks.py` (manual wiring if ever needed), `user/` (your extracted code), `standin/` (test-only stand-ins) |
| `pipeline/` | `fetch_dem`, `fetch_osm`, `route`, `plan`, `terrain`, `layout`, `prepare`, `render`, `assemble`, `cloud` |
| `panel/` | the iPad control panel |
| `unreal/RockiesRide/` | the Unreal project; `Content/Python/` has `step1_setup.py`, `step2_build.py`, `render_setup.py` |
| `build/` | everything generated; safe to delete (`build/state/pipeline.log` and `unreal.log` are the logs) |
| `output/` | finished videos |
| `CREDITS.md` | OpenStreetMap and elevation data credits |

Command-line equivalents of the panel buttons, for a Terminal inside `C:\rockies-ride` after running `.venv\Scripts\activate`:
```
python -m pipeline.prepare            # Prepare map data
python -m pipeline.render preview     # Render preview
python -m pipeline.render full        # Render full 40-min ride (run again to resume)
python -m pipeline.render 35          # Render 35-min ride
python -m engine.adapter              # check your RideBuilder sections/graphics are read correctly
```

## Troubleshooting
- **"Stand-in engine" chip on the panel:** your notebook hasn't been extracted yet (step 7). Stand-in graphics are labelled *STAND-IN* on screen, so you can't mistake them for the real ones.
- **The adapter picked the wrong function or can't read a section field:** write the names in `engine/hooks.py` (it has examples), then run `python -m engine.adapter` to check.
- **Graphics look too small or too big in 4K:** if your `graphics_filters()` was written for 1080p and doesn't take a width or height, it is drawn at 1080p and scaled up exactly (default `graphics_native_height = 'auto'`). If it was written for 4K, set `graphics_native_height = 2160`.
- **OpenStreetMap download fails:** the public servers are sometimes busy. Wait 10 minutes and press *Prepare map data* again (it tries three servers).
- **Render stops with "Unreal could not prepare the render job":** open `build/state/unreal.log`. The most common causes are Unreal still being open (close it), or a wrong `editor_cmd` path in `config.toml`.
- **Forest missing after step 2:** check the Output Log for `PCG forest`. If your Unreal version names the PCG nodes differently, the script switches to the same altitude/slope placement done in advance (`forest_method = "scatter"`) and says so. You can also set this yourself in `config.toml`.
- **Road lines run sideways:** open material instance `M_RideRoad`, set `UVSwap` to 1, and save.
- **Grass missing:** create the Landscape Grass Type yourself (Content Browser → right-click → Foliage → Landscape Grass Type), name it `LGT_AlpineMeadow` in `/Game/Ride/Materials`, add your grass mesh, and run step1 again.
- **Out of disk space:** each minute of 4K frames uses ~30 GB while it is being rendered. Those frames are deleted after the minute is saved as video. Keep 300 GB free.

## Honest notes
- The Unreal scripts were written for the UE 5.4/5.5 Python API but **have not been run in Unreal yet**. Unreal renames some Python properties between versions. The scripts log and skip anything that doesn't match rather than stopping, and the panel log shows these warnings. The data, planning, graphics, music, encoding, upload and panel parts have been tested outside Unreal.
- The landscape import (step 8.4) is a short manual step, because Unreal has no reliable Python command for importing landscapes.
- The real tree species of the Rockies (Engelmann spruce, lodgepole pine, subalpine fir) aren't in Megascans exactly. Norway spruce and Scots pine are the closest look-alikes.
