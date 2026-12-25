"""Run the event deriver from this plugin: `python3 run.py [-C REPO] derive|log ARGS`.

The events skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import events  # noqa: E402

sys.exit(events.main(sys.argv[1:]))
