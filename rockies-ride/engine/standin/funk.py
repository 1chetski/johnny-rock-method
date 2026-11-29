"""STAND-IN funk generator - only used until your own funk.py is extracted.
A plain drum + bass groove so the pipeline can be tested end to end."""
import wave
import numpy as np

SR = 48000


def _bar(bpm, sr, rng):
    beat = 60.0 / bpm
    n = int(sr * beat * 4)
    t = np.arange(n) / sr
    out = np.zeros(n, np.float32)

    def hit(at, sig):
        i = int(at * sr)
        j = min(n, i + len(sig))
        out[i:j] += sig[: j - i]

    kt = np.arange(int(0.25 * sr)) / sr
    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-kt * 30)) * kt) * np.exp(-kt * 9)
    snare = rng.standard_normal(int(0.18 * sr)).astype(np.float32) * np.exp(-np.arange(int(0.18 * sr)) / sr * 22)
    hat = rng.standard_normal(int(0.04 * sr)).astype(np.float32) * np.exp(-np.arange(int(0.04 * sr)) / sr * 90)
    hat = np.diff(hat, prepend=0)
    for b in (0, 1.75, 2.5):
        hit(b * beat, 0.9 * kick)
    for b in (1, 3):
        hit(b * beat, 0.45 * snare)
    for k in range(16):
        hit(k * beat / 4, (0.18 if k % 2 else 0.1) * hat)
    notes = [41, 41, 44, 46, 41, 48, 46, 44]       # E-minor-ish funk line (MIDI)
    for k, m in enumerate(notes):
        f = 440 * 2 ** ((m - 69) / 12)
        d = int(beat / 2 * sr * 0.8)
        bt = np.arange(d) / sr
        sig = (np.sign(np.sin(2 * np.pi * f * bt)) * 0.3 + np.sin(2 * np.pi * f * bt)) * np.exp(-bt * 6)
        hit(k * beat / 2, 0.35 * sig)
    return out


def make_funk_track(sections, out_path, sr=SR):
    rng = np.random.default_rng(7)
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        for s in sections:
            secs = s["minutes"] * 60
            bar = _bar(s["bpm"], sr, rng)
            reps = int(np.ceil(secs * sr / len(bar)))
            data = np.tile(bar, reps)[: int(secs * sr)]
            data = np.clip(data, -1, 1)
            st = np.stack([data, data], 1)
            w.writeframes((st * 30000).astype("<i2").tobytes())
    return out_path
