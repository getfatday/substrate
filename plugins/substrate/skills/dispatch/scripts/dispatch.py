"""Run the dispatcher from this plugin: `python3 dispatch.py emit|subscriptions|replay|derived ARGS`.

The dispatch skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import dispatch  # noqa: E402

sys.exit(dispatch.main(sys.argv[1:]))
