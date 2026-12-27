"""Run a step of the map skill from this plugin.

    python3 run.py propose|show|confirm [ROOT] [--draft ID]    a repository's files, as kinds
    python3 run.py check|report FILE                           a work model
    python3 run.py list-types [--root ROOT]                    the kinds a repository has

The map skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import list_types, proposals, work  # noqa: E402

if sys.argv[1:2] == ["list-types"]:
    sys.exit(list_types.main(sys.argv[2:]))
sys.exit((work if sys.argv[1:2] in (["check"], ["report"]) else proposals).main(sys.argv[1:]))
