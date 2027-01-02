"""Run the checker from its folder: `python3 <folder>/substrate check ...`.

A host runs its materialized copy as `python3 .substrate/substrate check`, with no PYTHONPATH and
no Substrate installed. `python3 -m scripts.substrate check` runs it here.
"""
import sys
from pathlib import Path

if __package__:
    from .cli import ended, main
else:
    # Run as a folder: Python put the folder itself on the path. Put its parent there instead,
    # so the folder imports as the `substrate` package.
    sys.path[0] = str(Path(__file__).resolve().parent.parent)
    from substrate.cli import ended, main

sys.exit(ended(main))
