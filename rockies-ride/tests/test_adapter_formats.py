"""Checks the adapter reads common sections.py layouts. Run: python tests/test_adapter_formats.py"""
import sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import adapter, hooks

def run(sections, tuple_fields=None):
    m = types.ModuleType("sections"); m.SECTIONS = sections
    adapter._MODS.clear(); adapter._MODS["sections"] = m
    hooks.TUPLE_FIELDS = tuple_fields
    return adapter.load_sections("40"), adapter.load_sections("35", 6)

names = ["Warm Up","Flat Road","Tempo","Sprints","Climb","Hill Attack","Descent Recovery","Tempo","Sprint","Cool Down"]
mins = [5,4,5,4,6,5,3,3,2,3]
# 1) start/end as "mm:ss" strings + "20/40" sprint string
t = 0; A = []
for n, d in zip(names, mins):
    A.append({"Name": n, "Start": f"{t}:00", "End": f"{t+d}:00", "RPM": (80, 90), "Watts": 200, "BPM": 110,
              "Sprint Switching": "20s on / 40s off" if "Sprint" in n else None}); t += d
s40, s35 = run(A)
assert abs(s40.total - 2400) < 1 and abs(s35.total - 2100) < 1, (s40.total, s35.total)
assert s40.sections[3].intervals[0][:2] == (840.0, 860.0), s40.sections[3].intervals[:2]
assert s35.raw[5]["Start"] == "24:00" and s35.sections[5].name == "Descent Recovery"
assert [s.kind for s in s40.sections][:5] == ["warmup","flat","tempo","sprint","climb"]
# 2) tuples (name, minutes, rpm, watts, bpm, (on, off))
B = [(n, d, "85-95", "150-200", 100, (30, 30) if "Sprint" in n else None) for n, d in zip(names, mins)]
s40, s35 = run(B, ("name", "minutes", "rpm", "watts", "bpm", "sprint"))
assert abs(s40.total - 2400) < 1 and len(s35.sections) == 9 and len(s40.sections[3].intervals) == 8
# 3) durations in seconds
C = [{"title": n, "seconds": d * 60, "rpm": "90", "watts": "200", "bpm": 120} for n, d in zip(names, mins)]
s40, _ = run(C)
assert abs(s40.total - 2400) < 1 and s40.sections[6].terrain == "descent" and s40.sections[9].terrain == "lake"
print("adapter formats OK")
