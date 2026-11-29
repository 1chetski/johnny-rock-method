"""TEST ONLY: fakes rendered chunks (coloured test pictures) at low resolution
and runs the real assembly, graphics, music and checks - no Unreal needed.
    python scripts/selftest_assembly.py [40|35|preview]"""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.common import CHUNKS, PLAN, load_config, read_json
from pipeline import assemble, render

variant = sys.argv[1] if len(sys.argv) > 1 else "40"
cfg = load_config()
W, H = 640, 360
cfg["render"].update(width=W, height=H); cfg["preview"].update(width=W, height=H)
cfg["encode"]["graphics_native_height"] = 1080 if "--matte" in sys.argv else "auto"
plan = read_json(PLAN / "plan.json")
mode = "preview" if variant == "preview" else ("35" if variant == "35" else "full")
for c in render.build_chunks(mode, plan, cfg):
    out = CHUNKS / f"{c['id']}.mp4"
    if out.exists():
        continue
    n = c["f1"] - c["f0"]
    hue = (c["stretch"] * 47) % 360
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=30",
                    "-vf", f"hue=h={hue},drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
                           f"text='stretch {c['stretch']} frame %{{eif\\:n+{c['f0']}\\:d}}':fontsize=24:x=20:y=20:fontcolor=white",
                    "-frames:v", str(n), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
                    "-g", "60", str(out)], check=True)
outs = assemble.preview(plan, cfg) if mode == "preview" else assemble.full(plan, cfg, variant)
print("OK", outs)
