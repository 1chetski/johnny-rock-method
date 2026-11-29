"""One-time Google sign-in (Drive + YouTube). Run on the render computer:
    python scripts/connect_google.py
A browser opens: sign in with your Google account and allow access."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import cloud

cloud.credentials(interactive=True)
print("Google connected. You can close this window.")
