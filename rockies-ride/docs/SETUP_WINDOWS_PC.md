# Option A: your own Windows PC

Use this if you have a Windows 10/11 PC with an **NVIDIA RTX 4070 or better** (an RTX 4080/4090/5080/5090 is faster).

## Check the PC first
- **Graphics card:** right-click the Start button → Device Manager → Display adapters. It should say NVIDIA GeForce RTX 40-series or 50-series.
- **Memory:** Settings → System → About → Installed RAM. 32 GB is recommended. 16 GB works if you set `near_tile_px = 2017` in `config.toml`.
- **Disk:** at least **300 GB free** on a fast SSD (Unreal + Megascans ≈ 120 GB, rendering ≈ 60 GB, videos ≈ 10 GB).
- **NVIDIA driver:** install the newest **Studio** driver with the NVIDIA App (https://www.nvidia.com/en-us/software/nvidia-app/).

## Install
Follow README steps 1 to 9 in order. Short version:
1. Epic Games Launcher → Unreal Engine 5.5 (or newer).
2. Fab → add the Megascans assets.
3. Python 3.12 (tick **Add to PATH**).
4. `winget install Gyan.FFmpeg` in Terminal.
5. Copy the folder to `C:\rockies-ride`, double-click `install.bat`, set your password in `config.toml`, and connect Google (`connect_google.bat`).
6. Tailscale on the PC and the iPad, then `tailscale serve --bg 8765` once, then `start_panel.bat` (and `install_autostart.bat` if you want it to start by itself).
7 to 9. On the iPad: extract the notebook, Prepare map data, build the level in Unreal, then Render preview.

## Keep the PC rendering for a day or more
- **Settings → System → Power → Screen and sleep:** set *When plugged in, put my device to sleep after* to **Never**. The screen can turn off; the PC must not sleep.
- **Windows Update:** Settings → Windows Update → **Pause updates** for 1 week while a full ride renders, so it doesn't restart in the middle. (If it does restart anyway, press Resume. Nothing is lost except the frames from the last few seconds.)
- Close games and other heavy programs. Rendering uses the whole graphics card.
- Make sure the PC has good airflow. The GPU runs at full power for many hours.

## Every time after that
1. Make sure the PC is on and `start_panel.bat` is running (or set it to start by itself).
2. Open the panel on the iPad, then tap Render.
