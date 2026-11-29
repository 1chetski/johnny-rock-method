#!/bin/sh
# TEST ONLY: stand-in for UnrealEditor-Cmd (see fake_unreal.py)
exec python3 "$(dirname "$0")/fake_unreal.py" "$@"
