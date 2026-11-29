"""STAND-IN sections - used only until your RideBuilder.ipynb is extracted.
Replace by running:  python -m engine.extract_notebook RideBuilder.ipynb"""

SECTIONS = [
    {"name": "Warm-Up",          "minutes": 5, "rpm": "80-90",   "watts": "120-150", "bpm": 100, "sprint": None},
    {"name": "Flat Road",        "minutes": 4, "rpm": "90-95",   "watts": "160-190", "bpm": 108, "sprint": None},
    {"name": "Tempo",            "minutes": 5, "rpm": "90-100",  "watts": "190-220", "bpm": 112, "sprint": None},
    {"name": "Sprints",          "minutes": 4, "rpm": "100-115", "watts": "250-350", "bpm": 120, "sprint": (20, 40)},
    {"name": "Climb",            "minutes": 6, "rpm": "65-75",   "watts": "200-240", "bpm": 96,  "sprint": None},
    {"name": "Climb Attacks",    "minutes": 5, "rpm": "70-85",   "watts": "230-300", "bpm": 100, "sprint": (30, 60)},
    {"name": "Descent Recovery", "minutes": 3, "rpm": "85-95",   "watts": "90-120",  "bpm": 104, "sprint": None},
    {"name": "Tempo Push",       "minutes": 3, "rpm": "95-100",  "watts": "200-230", "bpm": 116, "sprint": None},
    {"name": "Sprint Finale",    "minutes": 2, "rpm": "105-120", "watts": "280-380", "bpm": 124, "sprint": (15, 15)},
    {"name": "Cool-Down",        "minutes": 3, "rpm": "75-85",   "watts": "90-110",  "bpm": 92,  "sprint": None},
]
