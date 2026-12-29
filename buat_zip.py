#!/usr/bin/env python3
"""Buat zip rilis Linux dan Windows di folder dist/."""
import zipfile
from pathlib import Path

from pasang import FILES

here = Path(__file__).resolve().parent
(here / "dist").mkdir(exist_ok=True)
for system, launcher in (("linux", "install.sh"), ("windows", "install.bat")):
    out = here / "dist" / f"tiktok-live-obs-{system}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES + ("pasang.py", launcher):
            z.write(here / name, name)
    print(out)
