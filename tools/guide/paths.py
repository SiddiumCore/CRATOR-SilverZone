"""Folders and ports shared by the in-app Guide tooling (standard library only).

Every script in tools/guide imports this module, so the whole tool chain is
moved by three environment variables:

    CRATOR_GUIDE_WORK        work folder, default <system temp>/crator-guide. It holds
                             demo-pristine/  output of make_guide_demo.py (never edited)
                             demo/           the copy the dev agent and the captures use (make_copy.py)
                             raw/            captured PNGs before convert.py
                             and the scratch folders the capture scripts create
    CRATOR_GUIDE_AGENT_PORT  dev agent port, default 5780
    CRATOR_GUIDE_VITE_PORT   Vite dev server port, default 5300

Nothing here touches the real user data (%APPDATA%\\CRATOR or
~/Library/Application Support/CRATOR): the dev agent is pointed at
demo/userdata through CRATOR_USER_DATA.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORK = Path(os.environ.get("CRATOR_GUIDE_WORK") or Path(tempfile.gettempdir()) / "crator-guide").expanduser().resolve()
PRISTINE = WORK / "demo-pristine"
DEMO = WORK / "demo"
RAW = WORK / "raw"
SHOTS = REPO / "web" / "src" / "guide" / "shots"
AGENT = int(os.environ.get("CRATOR_GUIDE_AGENT_PORT") or 5780)
VITE = int(os.environ.get("CRATOR_GUIDE_VITE_PORT") or 5300)
AGENT_URL = f"http://127.0.0.1:{AGENT}"
VITE_ORIGIN = f"http://127.0.0.1:{VITE}"
# A folder holding this file was made by make_guide_demo.py / make_copy.py and may be replaced.
DEMO_MARKER = ".crator-guide-demo"
