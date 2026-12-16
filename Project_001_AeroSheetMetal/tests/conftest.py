"""Keep the DXF font cache in the ignored project scratch directory, also in subprocesses."""

import os
from pathlib import Path

os.environ["XDG_CACHE_HOME"] = str(Path(__file__).resolve().parents[1] / "tmp" / "cache")
