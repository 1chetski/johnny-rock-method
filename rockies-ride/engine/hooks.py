"""Optional manual wiring for your RideBuilder engine.

The adapter (engine/adapter.py) finds your functions automatically. If it ever
picks the wrong one, or reports "could not find ...", write the exact names here.
Leave a value as None to keep automatic detection.

Example:
    SECTIONS_NAME = "SECTIONS"            # the list in sections.py
    GRAPHICS_FUNCTION = "graphics_filters" # in ridebuilder.py
    MUSIC_FUNCTION = "make_funk_track"     # in funk.py
    LOUDNESS_FUNCTION = "normalize_lufs"   # in ridebuilder.py
"""

SECTIONS_NAME = None        # name of the sections list (or a function returning it) in sections.py
GRAPHICS_FUNCTION = None    # usually "graphics_filters" in ridebuilder.py
MUSIC_FUNCTION = None       # function in funk.py that makes the music
LOUDNESS_FUNCTION = None    # function in ridebuilder.py that brings audio to -14 LUFS

# If your sections are plain tuples, say what each position means, e.g.
# TUPLE_FIELDS = ("name", "minutes", "rpm", "watts", "bpm", "sprint")
TUPLE_FIELDS = None

# Extra keyword arguments to pass to your functions (if they need something the
# adapter can't guess), e.g. {"font": "C:/Windows/Fonts/arialbd.ttf"}
GRAPHICS_EXTRA_KWARGS = {}
MUSIC_EXTRA_KWARGS = {}
LOUDNESS_EXTRA_KWARGS = {}
