"""Run Substrate's bring-in from this plugin: `python3 run.py --kind NAME [PATH ...]`, or `--apply DRAFT [--dry-run]`.

The bring-in skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import bring_in  # noqa: E402

sys.exit(bring_in.main(sys.argv[1:]))
