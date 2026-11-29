"""Join the rendered minutes, cross-fade between real road stretches, add the
RideBuilder graphics (RPM | WATTS | BPM bar, section name, countdown, NEXT:)
and the funk music at -14 LUFS, and export:

  output/rockies_ride_40min_4k.mp4    H.264 High, ~16 Mbps, AAC 256 kbps, faststart, 2 s keyframes
  output/rockies_ride_40min_1080p.mp4
  (and the same for the 35-minute version)
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from engine import adapter
from pipeline.common import AUDIO, CHUNKS, OUTPUT, STATE, ffmpeg_bin, get_logger, probe_frames, run

log = get_logger("assemble")


# ---------------------------------------------------------------------------
# Music
# ---------------------------------------------------------------------------
def music_for(ss: adapter.SectionSet, variant: str) -> Path:
    key = hashlib.sha1(json.dumps([s.to_dict() for s in ss.sections], sort_keys=True).encode()).hexdigest()[:10]
    final = AUDIO / f"music_{variant}_{adapter.engine_source()}_{key}_m14lufs.wav"
    if final.exists():
        return final
    raw = AUDIO / f"music_{variant}_{key}_raw.wav"
    log.info("making the funk music (%s min) with funk.py", round(ss.total / 60, 1))
    adapter.make_music(ss, raw)
    log.info("bringing the music to -14 LUFS with ridebuilder")
    adapter.loudness_master(raw, final, ss.total)
    try:
        log.info("music loudness: %.1f LUFS", adapter.measure_lufs(final))
    except Exception:  # noqa: BLE001
        pass
    return final


# ---------------------------------------------------------------------------
# Graphics
# ---------------------------------------------------------------------------
def graphics_graph(ss: adapter.SectionSet, cfg, in_label: str, out_label: str, width: int, height: int,
                   fps: int, time_offset: float = 0.0, tag: str = "") -> str:
    """filter_complex text that draws your RideBuilder graphics onto [in_label]."""
    native = adapter.graphics_native_height(cfg)
    shift = f"setpts=PTS+{time_offset}/TB," if time_offset else ""
    unshift = ",setpts=PTS-STARTPTS" if time_offset else ""
    if native is None or native == height:
        g = adapter.graphics_filter(ss, width, height, fps)
        return f"[{in_label}]{shift}{g}{unshift}[{out_label}]"
    # Graphics designed for another size: draw them at that size on black and on white,
    # recover exact colour + transparency, scale, and lay over the video. Identical look.
    nw = int(round(native * width / height / 2) * 2)
    g = adapter.graphics_filter(ss, nw, native, fps)
    dur = ss.total + 5
    return (
        f"color=c=black:s={nw}x{native}:r={fps}:d={dur},format=rgb24,{shift}{g}{unshift},split[gb0{tag}][gb1{tag}];"
        f"color=c=white:s={nw}x{native}:r={fps}:d={dur},format=rgb24,{shift}{g}{unshift}[gw{tag}];"
        f"[gw{tag}][gb0{tag}]blend=all_mode=difference,format=gray,negate[ga{tag}];"
        f"[gb1{tag}][ga{tag}]alphamerge,scale={width}:{height}:flags=lanczos,format=yuva420p[gfx{tag}];"
        f"[{in_label}][gfx{tag}]overlay=0:0:alpha=premultiplied:shortest=1[{out_label}]")


def video_args(height: int, cfg) -> list[str]:
    e = cfg["encode"]
    hd = height >= 2000
    gop = str(int(e["keyframe_seconds"] * cfg["ride"]["fps"]))
    return ["-c:v", "libx264", "-profile:v", "high", "-level:v", "5.1" if hd else "4.2",
            "-preset", "slow", "-pix_fmt", "yuv420p",
            "-b:v", e["video_bitrate_4k"] if hd else e["video_bitrate_1080"],
            "-maxrate", e["video_maxrate_4k"] if hd else e["video_maxrate_1080"],
            "-bufsize", "32M" if hd else "16M",
            "-g", gop, "-keyint_min", gop, "-sc_threshold", "0",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart"]


def audio_args(cfg) -> list[str]:
    return ["-c:a", "aac", "-b:a", cfg["encode"]["audio_bitrate"], "-ar", "48000", "-ac", "2"]


# ---------------------------------------------------------------------------
# Full ride
# ---------------------------------------------------------------------------
def _stretch_runs(plan: dict, st: dict, step: int) -> list[tuple[Path, int, int]]:
    """Join a stretch's finished 1-minute chunks into clips of back-to-back chunks.
    Returns [(clip, local_first_frame, local_end_frame)]. (The 35-min ride skips
    chunks in the middle of a stretch, so a stretch can have two runs.)"""
    have = []
    for c, lf0 in enumerate(range(0, st["frames"], step)):
        f = CHUNKS / f"full_s{st['id']:02d}_c{c + 1:03d}.mp4"
        if f.exists():
            have.append((f, lf0, min(st["frames"], lf0 + step)))
    runs, cur = [], []
    for item in have:
        if cur and item[1] != cur[-1][2]:
            runs.append(cur)
            cur = []
        cur.append(item)
    if cur:
        runs.append(cur)
    out = []
    for k, run_ in enumerate(runs):
        clip = CHUNKS / f"stretch_{st['id']:02d}_{run_[0][1]:06d}_{run_[-1][2]:06d}.mp4"
        if not (clip.exists() and clip.stat().st_mtime > max(f.stat().st_mtime for f, _, _ in run_)):
            lst = clip.with_suffix(".txt")
            lst.write_text("".join(f"file '{f.name}'\n" for f, _, _ in run_), encoding="utf-8")
            run([ffmpeg_bin(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", clip], log)
        out.append((clip, run_[0][1], run_[-1][2]))
    return out


def pieces_for(plan: dict, variant: str, remove_index: int) -> list[dict]:
    """Clips in output order: (stretch, local frame range, where it goes in the output)."""
    from pipeline.plan import ride_ranges
    ranges = ride_ranges(plan, variant, remove_index)
    pieces = []
    removed = 0
    for k, (a, b) in enumerate(ranges):
        if k:
            removed = a - ranges[k - 1][1] + int(plan["fade_seconds"] * plan["fps"])
        for st in plan["stretches"]:
            s0 = max(a, st["ride_frame_start"])
            s1 = min(b, st["ride_frame_end"])
            if s1 - s0 < 2:
                continue
            pieces.append({"stretch": st["id"], "lf0": s0 - st["ride_frame_start"], "lf1": s1 - st["ride_frame_start"],
                           "out_f0": s0 - (removed if k else 0)})
    pieces.sort(key=lambda p: p["out_f0"])
    return pieces


def full(plan: dict, cfg, variant: str = "40") -> list[Path]:
    fps = plan["fps"]
    rm = cfg["ride"]["remove_for_35min"]
    ss = adapter.load_sections(variant, rm)
    W, H = cfg["render"]["width"], cfg["render"]["height"]
    pieces = pieces_for(plan, variant, rm)
    step = cfg["render"]["chunk_seconds"] * fps
    runs = {st["id"]: _stretch_runs(plan, st, step) for st in plan["stretches"] if any(p["stretch"] == st["id"] for p in pieces)}
    music = music_for(ss, variant)

    inputs, parts = [], []
    for i, p in enumerate(pieces):
        clip, r0, r1 = next(((c, a, b) for c, a, b in runs[p["stretch"]] if a <= p["lf0"] and p["lf1"] <= b), (None, 0, 0))
        if clip is None:
            raise RuntimeError(f"Stretch {p['stretch']} frames {p['lf0']}-{p['lf1']} have not been rendered yet")
        inputs += ["-i", str(clip)]
        parts.append(f"[{i}:v]trim=start_frame={p['lf0'] - r0}:end_frame={p['lf1'] - r0},setpts=PTS-STARTPTS[p{i}]")
    # cross-fades where pieces overlap
    cur, cur_len = "p0", (pieces[0]["lf1"] - pieces[0]["lf0"]) / fps
    for i in range(1, len(pieces)):
        prev_end = pieces[i - 1]["out_f0"] + (pieces[i - 1]["lf1"] - pieces[i - 1]["lf0"])
        overlap = max(1, prev_end - pieces[i]["out_f0"]) / fps
        nxt = f"x{i}"
        parts.append(f"[{cur}][p{i}]xfade=transition=fade:duration={overlap:.4f}:offset={cur_len - overlap:.4f}[{nxt}]")
        cur_len += (pieces[i]["lf1"] - pieces[i]["lf0"]) / fps - overlap
        cur = nxt
    parts.append(f"[{cur}]trim=duration={ss.total},setpts=PTS-STARTPTS,fps={fps}[base]")
    parts.append(graphics_graph(ss, cfg, "base", "vout", W, H, fps))
    graph_file = STATE / f"filter_{variant}.txt"
    graph_file.write_text(";\n".join(parts), encoding="utf-8")

    name = cfg["encode"]["output_name_40" if variant == "40" else "output_name_35"]
    out4k = OUTPUT / f"{name}_4k.mp4"
    tmp = out4k.with_suffix(".part.mp4")
    n_in = len(pieces)
    run([ffmpeg_bin(), "-y", "-v", "warning", "-stats", *inputs, "-i", music,
         "-filter_complex_script", graph_file, "-map", "[vout]", "-map", f"{n_in}:a",
         *video_args(H, cfg), *audio_args(cfg), "-t", f"{ss.total}", tmp], log)
    tmp.replace(out4k)
    out1080 = OUTPUT / f"{name}_1080p.mp4"
    tmp = out1080.with_suffix(".part.mp4")
    run([ffmpeg_bin(), "-y", "-v", "warning", "-stats", "-i", out4k, "-vf", "scale=1920:1080:flags=lanczos",
         *video_args(1080, cfg), "-c:a", "copy", tmp], log)
    tmp.replace(out1080)
    check(out4k, ss.total)
    check(out1080, ss.total)
    return [out4k, out1080]


def check(path: Path, seconds: float):
    from pipeline.common import probe_duration
    d = probe_duration(path)
    if abs(d - seconds) > 1.0:
        raise RuntimeError(f"{path.name} is {d:.1f} s long, expected {seconds:.1f} s")
    log.info("%s OK: %.1f min, %.0f MB", path.name, d / 60, path.stat().st_size / 1e6)


# ---------------------------------------------------------------------------
# Preview (3 x 20 s at 1080p, with graphics and music at the right ride times)
# ---------------------------------------------------------------------------
def preview(plan: dict, cfg) -> list[Path]:
    from pipeline.render import build_chunks, encode_chunk
    fps = plan["fps"]
    ss = adapter.load_sections("40")
    music = music_for(ss, "40")
    W, H = cfg["preview"]["width"], cfg["preview"]["height"]
    parts, inputs = [], []
    chunks = build_chunks("preview", plan, cfg)
    for i, c in enumerate(chunks):
        clip = encode_chunk(c, cfg)
        t0 = c["ride_f0"] / fps
        dur = (c["f1"] - c["f0"]) / fps
        inputs += ["-i", str(clip)]
        parts.append(f"[{i}:v]setpts=PTS-STARTPTS[v{i}]")
        parts.append(graphics_graph(ss, cfg, f"v{i}", f"g{i}", W, H, fps, time_offset=t0, tag=f"_{i}"))
        parts.append(f"[{len(chunks)}:a]atrim={t0}:{t0 + dur},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.3,afade=t=out:st={dur - 0.4}:d=0.4[a{i}]")
    parts.append("".join(f"[g{i}][a{i}]" for i in range(len(chunks))) + f"concat=n={len(chunks)}:v=1:a=1[vout][aout]")
    graph_file = STATE / "filter_preview.txt"
    graph_file.write_text(";\n".join(parts), encoding="utf-8")
    out = OUTPUT / "preview_1080p.mp4"
    run([ffmpeg_bin(), "-y", "-v", "warning", *inputs, "-i", music, "-filter_complex_script", graph_file,
         "-map", "[vout]", "-map", "[aout]", *video_args(H, cfg), *audio_args(cfg), out], log)
    return [out]
