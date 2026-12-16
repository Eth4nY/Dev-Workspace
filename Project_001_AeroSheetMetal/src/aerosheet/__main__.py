"""Module entrypoint for `python -m aerosheet`."""

import sys

from aerosheet.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
