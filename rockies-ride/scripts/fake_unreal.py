"""TEST ONLY: pretends to be UnrealEditor-Cmd so the render worker (chunks, pause,
resume, encoding) can be tested without Unreal. Writes test-pattern PNG frames.
Use:  RIDE_UNREAL_CMD="python scripts/fake_unreal.py" python -m pipeline.render preview"""
import json, os, subprocess, sys, time
args = sys.argv[1:]
if any(a.startswith("-run=pythonscript") for a in args):
    J = json.load(open(os.environ["RIDE_JOB"]))
    man = os.path.splitext(os.environ["RIDE_JOB"])[0] + ".utxt"
    json.dump(J, open(man, "w"))
    json.dump({"manifest": man, "ok": True}, open(J["result"], "w"))
    sys.exit(0)
cfgarg = next(a for a in args if a.startswith("-MoviePipelineConfig="))
J = json.load(open(cfgarg.split("=", 1)[1]))
os.makedirs(J["output_dir"], exist_ok=True)
seq = J["sequence"].split("/")[-1]
step = 100
for f in range(J["start"], J["end"], step):
    n = min(step, J["end"] - f)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={J['width']}x{J['height']}:r=30",
                    "-frames:v", str(n), "-start_number", str(f), os.path.join(J["output_dir"], f"{seq}.%06d.png")], check=True)
    time.sleep(0.5)
