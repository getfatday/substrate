"""Run Substrate's upgrade from this plugin: `python3 run.py upgrade|check ARGS`.

The upgrade skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import cli, upgrade  # noqa: E402

COMMANDS = {"upgrade": upgrade.main, "check": lambda args: cli.main(["check", *args])}

if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
    sys.exit(f"usage: run.py {{{'|'.join(COMMANDS)}}} ARGS")
sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]))
