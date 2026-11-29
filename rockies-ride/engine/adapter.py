"""Bridge between the Rockies Ride pipeline and your RideBuilder engine.

Your code (engine/user/funk.py, sections.py, ridebuilder.py) is used exactly as
written - this file only *calls* it. It:

* reads the 10 sections from sections.py and turns them into simple timing data
  the 3D ride needs (when each section starts/ends, what kind of riding it is,
  when sprints switch on and off);
* calls ridebuilder.graphics_filters() to get the FFmpeg filter that draws the
  RPM | WATTS | BPM bar, section name, countdown and NEXT: warnings;
* calls funk.py to make the music and ridebuilder's audio function to bring it
  to -14 LUFS.

If engine/user/ is empty (notebook not extracted yet) the stand-in modules in
engine/standin/ are used so the rest of the system can be tested. Stand-ins are
clearly marked on screen and the panel shows a warning: always extract your
notebook before rendering a real class video.
"""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import inspect
import json
import re
import subprocess
import sys
import wave
from dataclasses import dataclass, field, asdict
from pathlib import Path
from types import ModuleType

from engine import hooks

HERE = Path(__file__).resolve().parent
USER = HERE / "user"
STANDIN = HERE / "standin"
_MODS: dict[str, ModuleType] = {}


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def engine_source() -> str:
    """'user' when your extracted notebook code is present, else 'standin'."""
    return "user" if all((USER / f).exists() for f in ("funk.py", "sections.py", "ridebuilder.py")) else "standin"


def _load(name: str) -> ModuleType:
    if name in _MODS:
        return _MODS[name]
    folder = USER if engine_source() == "user" else STANDIN
    # The modules import each other by plain name ("from sections import SECTIONS")
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    spec = importlib.util.spec_from_file_location(name, folder / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    _MODS[name] = mod
    return mod


def modules() -> tuple[ModuleType, ModuleType, ModuleType]:
    return _load("sections"), _load("funk"), _load("ridebuilder")


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------
@dataclass
class Section:
    index: int                 # 1-based
    name: str
    start: float               # seconds from ride start
    end: float
    rpm: str = ""
    watts: str = ""
    bpm: float | None = None
    kind: str = "flat"         # warmup, flat, tempo, sprint, recovery, climb, descent, cooldown
    terrain: str = "flat"      # flat, climb, descent, lake
    # (t0, t1, 'sprint'|'easy') in ride seconds - from the section's sprint switching
    intervals: list = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self):
        return asdict(self)


_KIND_WORDS = [
    ("cooldown", ("cool",)),
    ("warmup", ("warm",)),
    ("descent", ("descent", "downhill", "descend", "decent")),
    ("climb", ("climb", "hill", "ascent", "summit", "mountain", "pass", "kom")),
    ("sprint", ("sprint", "attack", "surge", "burst")),
    ("tempo", ("tempo", "threshold", "push", "race", "power")),
    ("recovery", ("recover", "easy", "rest", "spin")),
    ("flat", ("flat", "road", "cruise", "endurance", "valley")),
]
_TERRAIN = {"warmup": "flat", "flat": "flat", "tempo": "flat", "sprint": "flat",
            "recovery": "flat", "climb": "climb", "descent": "descent", "cooldown": "lake"}


def classify(name: str) -> str:
    low = name.lower()
    for kind, words in _KIND_WORDS:
        if any(w in low for w in words):
            return kind
    return "flat"


def _as_mapping(entry) -> dict:
    if isinstance(entry, dict):
        return dict(entry)
    if hasattr(entry, "_asdict"):
        return dict(entry._asdict())
    if hasattr(entry, "__dataclass_fields__"):
        return {k: getattr(entry, k) for k in entry.__dataclass_fields__}
    if isinstance(entry, (list, tuple)):
        names = hooks.TUPLE_FIELDS or _guess_tuple_fields(entry)
        return {n: v for n, v in zip(names, entry)}
    if hasattr(entry, "__dict__"):
        return dict(vars(entry))
    raise TypeError(f"Don't know how to read a section of type {type(entry).__name__}; set TUPLE_FIELDS in engine/hooks.py")


def _guess_tuple_fields(entry) -> tuple:
    # Most common layout: (name, minutes, rpm, watts, bpm, [sprint switching])
    return ("name", "minutes", "rpm", "watts", "bpm", "sprint", "extra1", "extra2")[:len(entry)]


def _find_key(m: dict, *cands, contains: tuple = ()) -> str | None:
    lower = {k.lower() if isinstance(k, str) else k: k for k in m}
    for c in cands:
        if c in lower:
            return lower[c]
    for k in m:
        if isinstance(k, str) and any(s in k.lower() for s in contains):
            return k
    return None


def _num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, (list, tuple)) and v and all(isinstance(x, (int, float)) for x in v):
        return sum(v) / len(v)
    s = str(v).strip()
    m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", s)
    if m:                                    # mm:ss or h:mm:ss -> seconds (marked negative-free)
        a, b, c = m.groups()
        return (int(a) * 3600 + int(b) * 60 + int(c)) if c else (int(a) * 60 + int(b)) * 1.0
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    return sum(nums) / len(nums) if nums else None


def _is_clock(v) -> bool:
    return isinstance(v, str) and bool(re.fullmatch(r"\s*\d+:\d{1,2}(:\d{1,2})?\s*", v))


def _display(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "-".join(str(int(x) if float(x).is_integer() else x) for x in v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _find_sections_object(mod: ModuleType):
    if hooks.SECTIONS_NAME:
        obj = getattr(mod, hooks.SECTIONS_NAME)
        return hooks.SECTIONS_NAME, (obj() if callable(obj) else obj)
    for nm in ("SECTIONS", "RIDE_SECTIONS", "CLASS_SECTIONS", "sections", "ride_sections"):
        if hasattr(mod, nm):
            obj = getattr(mod, nm)
            obj = obj() if callable(obj) else obj
            if isinstance(obj, (list, tuple)) and obj:
                return nm, obj
    # any top-level list of 5-20 dicts/tuples/objects with a name-like field
    for nm, obj in vars(mod).items():
        if nm.startswith("_") or not isinstance(obj, (list, tuple)) or not 5 <= len(obj) <= 20:
            continue
        try:
            if all(any(isinstance(v, str) for v in _as_mapping(e).values()) for e in obj):
                return nm, obj
        except TypeError:
            continue
    for nm, fn in vars(mod).items():        # a function like get_sections()
        if callable(fn) and "section" in nm.lower() and not inspect.signature(fn).parameters:
            obj = fn()
            if isinstance(obj, (list, tuple)) and obj:
                return nm, obj
    raise LookupError("Could not find the list of sections in sections.py - set SECTIONS_NAME in engine/hooks.py")


@dataclass
class SectionSet:
    sections: list            # list[Section]
    raw: list                 # your original entries (retimed for the 35-min version)
    raw_name: str             # name of the list in sections.py
    total: float              # ride length, seconds

    def at(self, t: float) -> Section:
        for s in self.sections:
            if s.start <= t < s.end:
                return s
        return self.sections[-1]


def _parse_intervals(m: dict, start: float, end: float, kind: str) -> list:
    key = _find_key(m, "sprint", "switch", "switching", "intervals", "interval", "sprints",
                    "sprint_switch", "sprint_switching", "on_off",
                    contains=("sprint", "switch", "interval"))
    v = m.get(key) if key else None
    on = off = None
    explicit = None
    if isinstance(v, dict):
        on = _num(v.get("on") or v.get("sprint") or v.get("work") or v.get("hard"))
        off = _num(v.get("off") or v.get("easy") or v.get("rest") or v.get("recover"))
        if "times" in v:
            explicit = v["times"]
    elif isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
        on, off = float(v[0]), float(v[1])
    elif isinstance(v, (list, tuple)) and v and all(isinstance(x, (list, tuple)) for x in v):
        explicit = v                                   # [(t0, t1), ...] within the section
    elif isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        on = off = float(v)                            # switch every N seconds
    elif isinstance(v, str):
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v)]
        if len(nums) >= 2:
            on, off = nums[0], nums[1]
        elif len(nums) == 1:
            on = off = nums[0]
    elif v is True:
        on, off = 30.0, 30.0
    # separate keys like sprint_on / sprint_off
    if on is None:
        k_on = _find_key(m, "on", "work", "hard", "sprint_on", "on_s")
        k_off = _find_key(m, "off", "rest", "easy", "sprint_off", "off_s")
        if k_on and k_off and _num(m[k_on]) and _num(m[k_off]):
            on, off = _num(m[k_on]), _num(m[k_off])
    out = []
    if explicit:
        for a, b in explicit:
            a, b = float(a), float(b)
            if b <= end - start + 1:                   # relative to section
                a, b = a + start, b + start
            out.append((a, b, "sprint"))
        return out
    if on and off:
        t, state = start, "sprint"
        while t < end - 0.01:
            dur = on if state == "sprint" else off
            out.append((t, min(end, t + dur), state))
            t += dur
            state = "easy" if state == "sprint" else "sprint"
    return out


def load_sections(variant: str = "40", remove_index: int | None = None) -> SectionSet:
    sec_mod = _load("sections")
    raw_name, raw = _find_sections_object(sec_mod)
    raw = list(raw)
    maps = [_as_mapping(e) for e in raw]

    # --- timing -----------------------------------------------------------
    k_start = _find_key(maps[0], "start", "start_s", "start_sec", "t0", "begin", "from", "start_time", "start_min")
    k_end = _find_key(maps[0], "end", "end_s", "end_sec", "t1", "stop", "to", "end_time", "end_min")
    k_dur = _find_key(maps[0], "duration", "dur", "length", "seconds", "secs", "minutes", "mins", "min",
                      "duration_min", "duration_s", "duration_sec", "time", contains=("dur", "min"))
    starts, ends = [], []
    if k_start and k_end:
        starts = [_num(m[k_start]) for m in maps]
        ends = [_num(m[k_end]) for m in maps]
        clock = _is_clock(maps[0][k_start])
        unit = 1.0 if clock else (60.0 if (ends[-1] <= 120 or "min" in str(k_end).lower()) else 1.0)
        starts = [s * unit for s in starts]
        ends = [e * unit for e in ends]
    elif k_dur:
        durs = [_num(m[k_dur]) for m in maps]
        clock = _is_clock(maps[0][k_dur])
        unit = 1.0 if clock else (60.0 if (sum(durs) <= 120 or "min" in str(k_dur).lower()) else 1.0)
        t = 0.0
        for d in durs:
            starts.append(t)
            t += d * unit
            ends.append(t)
    else:
        raise LookupError("Could not find section times (start/end or duration) - see engine/hooks.py")

    k_name = _find_key(maps[0], "name", "title", "section", "label", contains=("name", "title"))
    k_rpm = _find_key(maps[0], "rpm", "cadence", contains=("rpm", "cadence"))
    k_watts = _find_key(maps[0], "watts", "watt", "power", "w", contains=("watt", "power"))
    k_bpm = _find_key(maps[0], "bpm", "music_bpm", "song_bpm", contains=("bpm",))

    secs = []
    for i, m in enumerate(maps):
        name = str(m.get(k_name, f"Section {i + 1}")) if k_name else f"Section {i + 1}"
        kind = classify(name)
        s = Section(index=i + 1, name=name, start=starts[i], end=ends[i],
                    rpm=_display(m.get(k_rpm)) if k_rpm else "",
                    watts=_display(m.get(k_watts)) if k_watts else "",
                    bpm=_num(m.get(k_bpm)) if k_bpm else None,
                    kind=kind, terrain=_TERRAIN[kind])
        s.intervals = _parse_intervals(m, s.start, s.end, kind)
        secs.append(s)

    # --- 35-minute version: drop one section and pull the rest forward ----
    if variant == "35":
        idx = (remove_index or 6) - 1
        removed = secs[idx]
        shift = removed.duration
        new_raw, new_secs = [], []
        for i, (entry, s) in enumerate(zip(raw, secs)):
            if i == idx:
                continue
            if i > idx:
                s = copy.deepcopy(s)
                s.start -= shift
                s.end -= shift
                s.intervals = [(a - shift, b - shift, st) for a, b, st in s.intervals]
                entry = _shift_raw(entry, k_start, k_end, shift, unit if (k_start and k_end) else None)
            new_raw.append(entry)
            new_secs.append(s)
        for j, s in enumerate(new_secs):
            s.index = j + 1
        secs, raw = new_secs, new_raw

    return SectionSet(sections=secs, raw=raw, raw_name=raw_name, total=secs[-1].end)


def _shift_raw(entry, k_start, k_end, shift_s, unit):
    """Copy a section entry with its start/end moved earlier (only if it stores times)."""
    if not (k_start and k_end and unit):
        return entry                       # durations only: removing the entry is enough

    def fix(v):
        if _is_clock(v):
            secs = _num(v) - shift_s
            return f"{int(secs // 60)}:{int(secs % 60):02d}"
        if isinstance(v, (int, float)):
            out = v - shift_s / unit
            return type(v)(out) if isinstance(v, int) and float(out).is_integer() else out
        return v

    if isinstance(entry, dict):
        e = dict(entry)
        e[k_start], e[k_end] = fix(e[k_start]), fix(e[k_end])
        return e
    if hasattr(entry, "_replace"):
        return entry._replace(**{k_start: fix(getattr(entry, k_start)), k_end: fix(getattr(entry, k_end))})
    if hasattr(entry, "__dataclass_fields__"):
        import dataclasses
        return dataclasses.replace(entry, **{k_start: fix(getattr(entry, k_start)), k_end: fix(getattr(entry, k_end))})
    if isinstance(entry, (list, tuple)):
        names = list(hooks.TUPLE_FIELDS or _guess_tuple_fields(entry))
        e = list(entry)
        for k in (k_start, k_end):
            if k in names:
                e[names.index(k)] = fix(e[names.index(k)])
        return type(entry)(e)
    e = copy.copy(entry)
    setattr(e, k_start, fix(getattr(e, k_start)))
    setattr(e, k_end, fix(getattr(e, k_end)))
    return e


@contextlib.contextmanager
def _sections_swapped(ss: SectionSet):
    """While your functions run, make any global that points at the original
    sections list point at this (possibly 35-minute) list instead."""
    sec_mod = _load("sections")
    _, original = _find_sections_object(sec_mod)
    patched = []
    new = type(original)(ss.raw) if isinstance(original, (list, tuple)) else ss.raw
    for mod in list(_MODS.values()):
        for nm, val in list(vars(mod).items()):
            if val is original:
                setattr(mod, nm, new)
                patched.append((mod, nm, val))
    try:
        yield new
    finally:
        for mod, nm, val in patched:
            setattr(mod, nm, val)


# ---------------------------------------------------------------------------
# Calling your functions with the right arguments
# ---------------------------------------------------------------------------
_ARG_ALIASES = {
    "sections": ("sections", "secs", "section_list", "plan", "schedule", "ride", "segments", "blocks", "class_plan"),
    "width": ("w", "width", "video_w", "vw", "frame_w"),
    "height": ("h", "height", "video_h", "vh", "frame_h"),
    "duration": ("duration", "total", "total_s", "total_seconds", "seconds", "length", "dur", "total_duration"),
    "fps": ("fps", "rate", "framerate", "frame_rate"),
    "out": ("out", "out_path", "output", "output_path", "path", "filename", "fname", "dest", "wav", "out_wav", "outfile"),
    "inp": ("inp", "in_path", "input", "input_path", "src", "source", "infile", "in_wav", "audio_in", "audio_path"),
    "sr": ("sr", "sample_rate", "samplerate", "rate_hz"),
    "minutes": ("minutes", "mins", "total_minutes"),
}


def _call(fn, values: dict, extra: dict):
    sig = inspect.signature(fn)
    kwargs, missing = {}, []
    for pname, p in sig.parameters.items():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        if pname in extra:
            kwargs[pname] = extra[pname]
            continue
        matched = False
        for key, aliases in _ARG_ALIASES.items():
            if pname.lower() in aliases and key in values:
                kwargs[pname] = values[key]
                matched = True
                break
        if not matched and p.default is p.empty:
            missing.append(pname)
    if missing:
        raise TypeError(f"{fn.__name__}() needs {missing}; add them to engine/hooks.py (…_EXTRA_KWARGS)")
    return fn(**kwargs)


def _pick(mod: ModuleType, explicit: str | None, prefer: tuple, words: tuple):
    if explicit:
        return getattr(mod, explicit)
    for nm in prefer:
        if callable(getattr(mod, nm, None)):
            return getattr(mod, nm)
    cands = [(nm, f) for nm, f in vars(mod).items()
             if inspect.isfunction(f) and not nm.startswith("_") and getattr(f, "__module__", "") == mod.__name__
             and any(w in nm.lower() for w in words)]
    if not cands:
        return None
    # the one with the most matching words wins
    cands.sort(key=lambda kv: -sum(w in kv[0].lower() for w in words))
    return cands[0][1]


def graphics_native_height(cfg) -> int | None:
    """Height the graphics should be drawn at, or None = draw at video size."""
    _, _, rb = modules()
    fn = _pick(rb, hooks.GRAPHICS_FUNCTION, ("graphics_filters",), ("graphics", "overlay", "hud"))
    setting = str(cfg["encode"].get("graphics_native_height", "auto"))
    if setting != "auto":
        return int(setting)
    params = {p.lower() for p in inspect.signature(fn).parameters}
    takes_size = bool(params & set(_ARG_ALIASES["width"] + _ARG_ALIASES["height"]))
    return None if takes_size else 1080


def graphics_filter(ss: SectionSet, width: int, height: int, fps: int) -> str:
    """The FFmpeg video filter chain from ridebuilder.graphics_filters()."""
    _, _, rb = modules()
    fn = _pick(rb, hooks.GRAPHICS_FUNCTION, ("graphics_filters",), ("graphics", "overlay", "hud"))
    if fn is None:
        raise LookupError("graphics_filters() not found in ridebuilder.py")
    with _sections_swapped(ss) as raw:
        res = _call(fn, {"sections": raw, "width": width, "height": height, "duration": ss.total, "fps": fps,
                         "minutes": ss.total / 60}, hooks.GRAPHICS_EXTRA_KWARGS)
    if isinstance(res, (list, tuple)):
        parts = [r for r in res if isinstance(r, str)]
        res = ",".join(p.strip().strip(",") for p in parts if p.strip())
    if not isinstance(res, str):
        raise TypeError(f"graphics_filters returned {type(res).__name__}, expected an FFmpeg filter string")
    return res.strip().rstrip(",").removeprefix("-vf").strip().strip('"')


def _write_wav(path: Path, data, sr: int):
    import numpy as np
    a = np.asarray(data)
    if a.ndim == 2 and a.shape[0] in (1, 2) and a.shape[1] > a.shape[0]:
        a = a.T
    if a.dtype.kind == "f":
        a = np.clip(a, -1, 1)
        a = (a * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if a.ndim == 1 else a.shape[1])
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(a.astype("<i2").tobytes())


def make_music(ss: SectionSet, out_wav: Path, sr: int = 48000) -> Path:
    """Run funk.py for this ride and leave a WAV file at out_wav."""
    _, funk, _ = modules()
    fn = _pick(funk, hooks.MUSIC_FUNCTION,
               ("make_funk_track", "make_funk", "render_funk", "generate_funk", "build_funk", "funk_track",
                "make_music", "render_music", "build_music", "render_track", "make_track", "generate"),
               ("funk", "music", "track", "song", "render", "generate", "build", "make"))
    if fn is None:
        raise LookupError("No music function found in funk.py - set MUSIC_FUNCTION in engine/hooks.py")
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with _sections_swapped(ss) as raw:
        res = _call(fn, {"sections": raw, "duration": ss.total, "out": str(out_wav), "sr": sr,
                         "minutes": ss.total / 60}, hooks.MUSIC_EXTRA_KWARGS)
    if out_wav.exists():
        return out_wav
    if isinstance(res, (str, Path)) and Path(res).exists():
        _ffmpeg_to_wav(Path(res), out_wav, sr)
        return out_wav
    if hasattr(res, "export"):                               # pydub.AudioSegment
        res.export(str(out_wav), format="wav")
        return out_wav
    if isinstance(res, tuple) and len(res) == 2:
        a, b = res
        data, rate = (a, b) if not isinstance(a, (int, float)) else (b, a)
        _write_wav(out_wav, data, int(rate))
        return out_wav
    if res is not None and hasattr(res, "shape"):
        _write_wav(out_wav, res, getattr(funk, "SR", getattr(funk, "SAMPLE_RATE", sr)))
        return out_wav
    raise RuntimeError(f"{fn.__name__}() did not produce audio we could read (returned {type(res).__name__})")


def _ffmpeg_to_wav(src: Path, dst: Path, sr: int):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", str(sr), "-ac", "2", str(dst)], check=True)


def loudness_master(in_wav: Path, out_wav: Path, total_seconds: float) -> Path:
    """Bring the music to -14 LUFS using ridebuilder's own audio function."""
    _, _, rb = modules()
    fn = _pick(rb, hooks.LOUDNESS_FUNCTION,
               ("normalize_lufs", "master_audio", "loudnorm", "normalize_audio", "lufs_normalize", "master"),
               ("lufs", "loud", "normal", "master", "audio"))
    if fn is not None:
        try:
            res = _call(fn, {"inp": str(in_wav), "out": str(out_wav), "duration": total_seconds},
                        hooks.LOUDNESS_EXTRA_KWARGS)
        except TypeError:
            res = None
            fn_needs_nothing = not inspect.signature(fn).parameters
            if fn_needs_nothing:
                res = fn()
        if Path(out_wav).exists():
            return Path(out_wav)
        if isinstance(res, str) and "loudnorm" in res:        # returned an audio filter string
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(in_wav), "-af", res,
                            "-ar", "48000", str(out_wav)], check=True)
            return Path(out_wav)
        if isinstance(res, (list, tuple)) and any("loudnorm" in str(x) for x in res):
            af = next(str(x) for x in res if "loudnorm" in str(x))
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(in_wav), "-af", af,
                            "-ar", "48000", str(out_wav)], check=True)
            return Path(out_wav)
    # Same standard as RideBuilder: two-pass EBU R128 loudnorm to -14 LUFS, -1 dBTP
    return _two_pass_loudnorm(Path(in_wav), Path(out_wav), -14.0)


def _two_pass_loudnorm(src: Path, dst: Path, target: float) -> Path:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af",
                        f"loudnorm=I={target}:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, check=True)
    js = json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}") + 1])
    af = (f"loudnorm=I={target}:TP=-1.0:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af, "-ar", "48000", str(dst)], check=True)
    return dst


def measure_lufs(path: Path) -> float:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "loudnorm=print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    js = json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}") + 1])
    return float(js["input_i"])


# ---------------------------------------------------------------------------
def self_check() -> str:
    lines = [f"Engine in use: {engine_source().upper()}"
             + ("  (stand-in! extract RideBuilder.ipynb before real renders)" if engine_source() == "standin" else "")]
    try:
        ss = load_sections()
        lines.append(f"Sections ({ss.raw_name}): {len(ss.sections)}, total {ss.total / 60:.1f} min")
        for s in ss.sections:
            sw = f", {len(s.intervals)} sprint switches" if s.intervals else ""
            lines.append(f"  {s.index:2d}. {s.name:<24} {s.start / 60:5.1f}-{s.end / 60:5.1f} min  "
                         f"kind={s.kind:<8} terrain={s.terrain:<7} rpm={s.rpm} watts={s.watts} bpm={s.bpm}{sw}")
        f = graphics_filter(ss, 1920, 1080, 30)
        lines.append(f"graphics_filters(): OK ({len(f)} characters)")
    except Exception as e:  # noqa: BLE001 - report everything to the user
        lines.append(f"PROBLEM: {e}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(self_check())
