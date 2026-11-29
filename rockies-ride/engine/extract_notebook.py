"""Pull funk.py, sections.py and ridebuilder.py out of RideBuilder.ipynb.

Usage (from the rockies-ride folder):
    python -m engine.extract_notebook path\\to\\RideBuilder.ipynb

The code is copied exactly as it is in the notebook - nothing is changed - into
engine/user/. Three ways of finding the code are tried, in this order:

1. Cells that start with  %%writefile funk.py  (or sections.py / ridebuilder.py).
2. Cells whose first line is a comment naming the file, e.g.  # funk.py  or
   # ==== ridebuilder.py ====.
3. If neither is found, cells are sorted by what they define:
   - a cell defining graphics_filters (and audio/loudness helpers) -> ridebuilder.py
   - a cell defining SECTIONS (a list of the ride sections)           -> sections.py
   - cells mentioning funk / groove / bass / drum synthesis           -> funk.py
   Cells that only *run* things (plots, ffmpeg calls, display) are skipped.

A report is written to engine/user/EXTRACT_REPORT.txt so you can see which cell
went where. If anything is wrong, open the notebook in Jupyter, add a first line
"# funk.py" (etc.) to the right cells and run this again.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

TARGETS = ("funk.py", "sections.py", "ridebuilder.py")
OUT = Path(__file__).resolve().parent / "user"

MAGIC_RE = re.compile(r"^\s*%%(?:writefile|file)\s+(?:-a\s+)?(\S+)", re.I)
NAME_RE = re.compile(r"^\s*#+\s*[=\-\s]*\s*(funk|sections|ridebuilder)(?:\.py)?\b", re.I)


def _cell_source(cell) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else src


def _strip_ipython(src: str) -> str:
    """Remove notebook-only lines (!pip, %magic, display()) that break a .py file."""
    keep = []
    for line in src.splitlines():
        s = line.lstrip()
        if s.startswith(("!", "%")) and not s.startswith("%%"):
            keep.append("# (notebook only) " + line)
        else:
            keep.append(line)
    return "\n".join(keep)


def _defines(src: str) -> tuple[set[str], set[str]]:
    """Return (functions/classes, top-level variable names) defined in a cell."""
    try:
        tree = ast.parse(_strip_ipython(src))
    except SyntaxError:
        return set(), set()
    funcs, names = set(), set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            funcs.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
    return funcs, names


def _is_definitions_cell(src: str) -> bool:
    try:
        tree = ast.parse(_strip_ipython(src))
    except SyntaxError:
        return False
    ok = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign,
          ast.AnnAssign, ast.AsyncFunctionDef)
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    return bool(body) and sum(isinstance(n, ok) for n in body) / len(body) >= 0.8


def extract(nb_path: Path) -> dict[str, str]:
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    cells = [c for c in nb.get("cells", []) if c.get("cell_type") == "code"]
    files: dict[str, list[str]] = {t: [] for t in TARGETS}
    report: list[str] = []

    # 1 + 2: explicit file markers
    for i, c in enumerate(cells):
        src = _cell_source(c)
        first = src.splitlines()[0] if src.strip() else ""
        m = MAGIC_RE.match(first)
        if m and Path(m.group(1)).name.lower() in TARGETS:
            name = Path(m.group(1)).name.lower()
            files[name].append("\n".join(src.splitlines()[1:]))
            report.append(f"cell {i}: %%writefile -> {name}")
            continue
        m = NAME_RE.match(first)
        if m:
            name = m.group(1).lower() + ".py"
            files[name].append(_strip_ipython(src))
            report.append(f"cell {i}: header comment -> {name}")

    # 3: heuristic sort for whatever is still missing
    missing = [t for t in TARGETS if not files[t]]
    if missing:
        for i, c in enumerate(cells):
            src = _cell_source(c)
            if not src.strip() or not _is_definitions_cell(src):
                continue
            funcs, names = _defines(src)
            low = src.lower()
            dest = None
            if "ridebuilder.py" in missing and (
                    "graphics_filters" in funcs or any(k in f.lower() for f in funcs
                                                       for k in ("lufs", "loudnorm", "audio", "drawtext"))):
                dest = "ridebuilder.py"
            elif "sections.py" in missing and any(n.upper() in ("SECTIONS", "RIDE_SECTIONS", "CLASS_SECTIONS")
                                                  for n in names | funcs):
                dest = "sections.py"
            elif "funk.py" in missing and any(k in low for k in ("funk", "groove", "bassline", "kick", "snare", "hihat", "hi_hat")):
                dest = "funk.py"
            if dest:
                files[dest].append(_strip_ipython(src))
                report.append(f"cell {i}: guessed from contents -> {dest}  (defines {sorted(funcs | names)[:8]})")

    # Shared imports: every extracted module gets the notebook's import-only cells
    import_cells = []
    for c in cells:
        src = _cell_source(c)
        try:
            tree = ast.parse(_strip_ipython(src))
        except SyntaxError:
            continue
        if tree.body and all(isinstance(n, (ast.Import, ast.ImportFrom)) for n in tree.body):
            import_cells.append(_strip_ipython(src))

    result = {}
    for name, parts in files.items():
        if not parts:
            report.append(f"!! {name}: NOT FOUND - see the note at the top of engine/extract_notebook.py")
            continue
        header = (f'"""{name} - extracted unchanged from {nb_path.name} by engine/extract_notebook.py."""\n')
        body = "\n\n".join(parts)
        pre = "\n".join(ic for ic in import_cells if ic not in body)
        # Let the modules import each other the way they did in the notebook
        glue = ("import sys as _sys, os as _os\n"
                "_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))\n")
        result[name] = header + glue + (pre + "\n\n" if pre else "") + body + "\n"

    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in result.items():
        (OUT / name).write_text(text, encoding="utf-8")
    (OUT / "EXTRACT_REPORT.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    return result


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    nb = Path(argv[0]) if argv else Path(__file__).resolve().parent.parent / "RideBuilder.ipynb"
    if not nb.exists():
        print(f"Notebook not found: {nb}\nPut RideBuilder.ipynb in the rockies-ride folder and run again.")
        return 1
    got = extract(nb)
    print((OUT / "EXTRACT_REPORT.txt").read_text())
    for t in TARGETS:
        print(("OK      " if t in got else "MISSING ") + t)
    if len(got) == len(TARGETS):
        from engine import adapter
        print(adapter.self_check())
    return 0 if len(got) == len(TARGETS) else 2


if __name__ == "__main__":
    sys.exit(main())
