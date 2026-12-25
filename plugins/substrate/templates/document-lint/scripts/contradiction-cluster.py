#!/usr/bin/env python3
"""Run the contradiction clustering, `substrate contradiction`, from the checker this skill's host holds.

The checker is `.substrate/substrate` at the host's root, where materialize writes it, or
`scripts/substrate` in Substrate's own repository. The first folder above this file that holds
one is the host. Every argument passes through.
"""
import sys
from pathlib import Path

for up in Path(__file__).resolve().parents:
    checker = next((c for c in (up / "scripts" / "substrate", up / ".substrate" / "substrate") if (c / "cli.py").is_file()), None)
    if checker is not None:
        sys.path.insert(0, str(checker.parent))
        from substrate.cli import main

        sys.exit(main(["contradiction", *sys.argv[1:]]))
sys.exit("no Substrate checker above " + str(Path(__file__).resolve().parent) + ": run materialize on the host first")
