"""Run Substrate's link enricher: `python3 <this skill's folder>/scripts/enrich.py [--root ROOT] --kind NAME [--field NAME]`, or `--apply FILE [--dry-run]`.

The enricher is a module of the host's own copy of Substrate's checker, `.substrate/substrate/` at
the repository's root, which materialize writes. This file finds that copy from its own place, so
it runs from any folder with nothing installed.
"""
import sys
from pathlib import Path

home = next((p / ".substrate" for p in Path(__file__).resolve().parents if (p / ".substrate" / "substrate" / "enrich.py").is_file()), None)
if home is None:
    print("enrich: no .substrate/substrate/ above this skill holds the enricher; run Substrate's materialize on this repository", file=sys.stderr)
    sys.exit(2)
sys.path.insert(0, str(home))

from substrate.enrich import main

sys.exit(main())
