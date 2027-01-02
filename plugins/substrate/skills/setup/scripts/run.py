"""Set Substrate up in a repository, or bring it up to date: `python3 run.py ROOT [--yes PLAN]`.

The setup skill calls this file by path, so it works from any folder with nothing installed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root

from scripts.substrate import setup  # noqa: E402

sys.exit(setup.main())
