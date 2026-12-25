"""Run Substrate's list-types from this plugin: `python3 run.py list-types|upgrade ARGS`.

The list-types skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import list_types, upgrade  # noqa: E402

COMMANDS = {"list-types": list_types.main, "upgrade": upgrade.main}

if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
    sys.exit(f"usage: run.py {{{'|'.join(COMMANDS)}}} ARGS")
sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]))
