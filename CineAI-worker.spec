# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

data = Path(SPECPATH) / "data"
a = Analysis(
    ["cineai_rpc.py"],
    datas=[(str(data / name), "data") for name in (
        "catalog.json.gz", "ratings.csv.gz", "MovieLens-README.txt", "SOURCES.md",
        "review-headlines.json", "russian-catalog.json.gz", "film-metadata.json.gz",
    )],
    hiddenimports=["sklearn.utils._weight_vector"],
    excludes=["tkinter", "_tkinter", "pyi_splash", "desktop_splash", "desktop_ui",
              "matplotlib", "pytest", "notebook"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CineAI-worker",
          console=True, upx=False, icon="assets/cineai.ico")
collect = COLLECT(exe, a.binaries, a.datas, name="CineAI-worker", strip=False, upx=False)
