# Option B: a rented cloud GPU computer (pay only while it's working)

You rent a Windows computer with an NVIDIA graphics card on **Amazon Web Services (AWS)**. Switch it on to render and switch it off when it's done. While it is off you only pay for its disk (about US$25 a month for 300 GB). The control panel can switch it off by itself when a render and upload finish.

> Prices change, so check them on the AWS page before you start. As a guide, a `g5.2xlarge` Windows computer costs about **US$1.50 to 2.50 per hour** while it's on. A full 40-minute 4K ride takes roughly 30 to 50 hours on it, so about **US$60 to 120 per ride**. The preview is about US$2. Setting `temporal_samples = 4` in `config.toml` roughly halves the time.

## 1. Create the AWS account (once)
1. Go to https://aws.amazon.com and click **Create an AWS account**. You need a credit card.
2. Pick a region close to you, using the region menu at the top right, for example **US West (Oregon)** or **Canada (Central)**. Use the same region every time.
3. **Ask for a GPU quota.** New accounts can't start GPU computers until you ask:
   1. Search for **Service Quotas** → AWS services → **Amazon Elastic Compute Cloud (Amazon EC2)**.
   2. Find **Running On-Demand G and VT instances** and click **Request increase**. Ask for **8** (the number counts processor cores, and `g5.2xlarge` has 8).
   3. Approval usually takes a few hours to a day.
4. **Set a budget alarm:** search for **Budgets** → Create budget → *Monthly cost budget* → for example US$150, with an email alert. That way a computer left running can't surprise you.

## 2. Create the computer (once)
1. Search for **EC2** → **Launch instance**.
2. **Name:** `rockies-render`.
3. **Image:** click *Browse more AMIs* → *AWS Marketplace* → search **"NVIDIA RTX Virtual Workstation - WinServer 2022"** and select it. It comes with the NVIDIA graphics driver already installed. Its page shows any extra software fee.
4. **Instance type:** `g5.2xlarge` (NVIDIA A10G, 24 GB GPU memory, 32 GB RAM). If that isn't available, `g6e.2xlarge` also works.
5. **Key pair:** *Create new key pair* → name it `rockies` → download it (needed once, to get the Windows password).
6. **Network:** leave the defaults. You will use Tailscale, so you don't need to open any ports.
7. **Storage:** change the disk to **400 GiB**, type **gp3**.
8. Click **Launch instance**.
9. **Make "shut down" stop the computer instead of deleting it:** select the instance → Actions → Instance settings → **Change shutdown behavior** → **Stop**. (This is the default, but check it.)

## 3. Connect to it the first time (from a laptop or PC)
1. Select the instance → **Connect** → **RDP client** → *Get password* → upload the `rockies.pem` key → copy the password.
2. Download the remote desktop file and open it. Windows has Remote Desktop built in; on a Mac use **Windows App** from the App Store. Log in as `Administrator` with that password.
3. On the iPad you can use the **Windows App** too, but the setup is easier with a keyboard and mouse.

## 4. Install everything on it
Inside the cloud computer, follow **README steps 1 to 8** exactly as for a normal PC (Epic Games Launcher, Unreal, Fab assets, Python, FFmpeg, this folder at `C:\rockies-ride`, `install.bat`, `connect_google.bat`, Tailscale).

Then:
1. In `config.toml`, set `shutdown_when_finished = true`. After a full ride is uploaded to Google Drive, the computer switches itself off and the hourly cost stops.
2. Double-click **`install_autostart.bat`**. The control panel then starts every time the computer starts.
3. **Make Windows log in automatically**, so the panel starts without you connecting by remote desktop:
   1. Run `netplwiz`.
   2. Untick *Users must enter a user name and password*, then enter the password.
   3. If the tick box isn't shown, use Microsoft's **Autologon** tool instead: https://learn.microsoft.com/sysinternals/downloads/autologon.
4. In Tailscale on the cloud computer, open the admin console (https://login.tailscale.com/admin/machines) → the machine → **⋯ → Disable key expiry**, so it stays connected for months.
5. Run `tailscale serve --bg 8765` once, as in README step 6.

## 5. Every time you want to render
1. **Switch it on.** On the iPad, open the **AWS Console** app (or https://console.aws.amazon.com in Safari) → EC2 → Instances → select `rockies-render` → **Instance state → Start**.
2. Wait about 3 minutes, then open your control-panel address (the `https://rockies-render....ts.net` one) in Safari.
3. Tap **Render full 40-min ride**. You can close Safari: it keeps going.
4. When it's done and uploaded, the computer switches itself off. To stop it early, tap **Pause**, then in the AWS app choose **Instance state → Stop**. Next time, start it and tap **Resume**.

**Always make sure it shows *Stopped* when you're not rendering.** A forgotten running computer costs money every hour. The budget alarm from step 1.4 emails you if that happens.

## Why not Linux or a cheaper GPU rental?
Unreal Engine with Fab/Megascans, Movie Render Queue and the Windows launcher is by far the easiest to set up and keep working on **Windows**, and AWS lets you stop a Windows GPU computer while keeping its disk. Cheaper GPU rental sites are mostly Linux-only containers that are wiped when stopped, so you would reinstall Unreal and the assets (over 100 GB) every time.
