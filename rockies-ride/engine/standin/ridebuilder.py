"""STAND-IN ridebuilder graphics - only used until your own ridebuilder.py is extracted.
Draws a simple bottom bar so the pipeline can be tested. Marked 'STAND-IN' on screen."""
import os
import subprocess

_FONTS = [r"C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]


def _font():
    for f in _FONTS:
        if os.path.exists(f):
            return f.replace(":", "\\:")
    return None


def _esc(s):
    return str(s).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def graphics_filters(sections, w=1920, h=1080):
    font = _font()
    ff = f"fontfile='{font}':" if font else ""
    bar_h = int(h * 0.09)
    fs = int(h * 0.035)
    parts = [f"drawbox=x=0:y=ih-{bar_h}:w=iw:h={bar_h}:color=black@0.55:t=fill"]
    t = 0.0
    times = []
    for s in sections:
        times.append((t, t + s["minutes"] * 60, s))
        t += s["minutes"] * 60
    for i, (a, b, s) in enumerate(times):
        en = f"between(t,{a},{b - 0.001})"
        txt = _esc(f"RPM {s['rpm']}  |  WATTS {s['watts']}  |  BPM {s['bpm']}")
        parts.append(f"drawtext={ff}text='{txt}':fontsize={fs}:fontcolor=white:x=(w-tw)/2:y=h-{bar_h}+({bar_h}-th)/2:enable='{en}'")
        parts.append(f"drawtext={ff}text='{_esc(s['name'].upper())}':fontsize={fs}:fontcolor=white:x={int(w*0.02)}:y=h-{bar_h}+({bar_h}-th)/2:enable='{en}'")
        cd = (f"%{{eif\\:trunc(({b}-t)/60)\\:d}}\\:%{{eif\\:mod(trunc({b}-t)\\,60)\\:d\\:2}}")
        parts.append(f"drawtext={ff}text='{cd}':fontsize={fs}:fontcolor=white:x=w-tw-{int(w*0.02)}:y=h-{bar_h}+({bar_h}-th)/2:enable='{en}'")
        if i + 1 < len(times):
            nxt = times[i + 1][2]
            parts.append(f"drawtext={ff}text='NEXT\\: {_esc(nxt['name'].upper())}':fontsize={int(fs*1.2)}:fontcolor=yellow:"
                         f"box=1:boxcolor=black@0.5:boxborderw={int(fs*0.4)}:x=(w-tw)/2:y=h-{bar_h}-th-{int(h*0.05)}:"
                         f"enable='between(t,{b - 15},{b - 0.001})'")
    parts.append(f"drawtext={ff}text='STAND-IN GRAPHICS':fontsize={int(fs*0.6)}:fontcolor=white@0.6:x={int(w*0.02)}:y={int(h*0.03)}")
    return ",".join(parts)


def normalize_lufs(inp, out, target=-14.0):
    import json
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", inp, "-af", f"loudnorm=I={target}:TP=-1:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    js = json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}") + 1])
    af = (f"loudnorm=I={target}:TP=-1:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", inp, "-af", af, "-ar", "48000", out], check=True)
    return out
