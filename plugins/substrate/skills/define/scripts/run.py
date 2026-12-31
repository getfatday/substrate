"""Run a Substrate command from this plugin: `python3 run.py define|try|sidecar|migrate|list-types|materialize|upgrade|check ARGS`.

The define skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import cli, define, list_types, materialize, migrate, sidecar, try_lessons, upgrade  # noqa: E402

COMMANDS = {"define": define.main, "try": try_lessons.main, "sidecar": sidecar.main, "migrate": migrate.main, "list-types": list_types.main, "materialize": materialize.main, "upgrade": upgrade.main, "check": lambda args: cli.main(["check", *args])}

if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
    sys.exit(f"usage: run.py {{{'|'.join(COMMANDS)}}} ARGS")
sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]))
