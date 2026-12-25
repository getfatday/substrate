"""Run a step of the map skill from this plugin: `python3 run.py propose|show|confirm [ROOT] [--draft ID]`.

The map skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import proposals  # noqa: E402

sys.exit(proposals.main(sys.argv[1:]))
