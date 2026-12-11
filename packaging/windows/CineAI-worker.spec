# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH).resolve().parents[1]
data = root / "data"
a = Analysis(
    [str(Path(SPECPATH) / "worker.py")],
    pathex=[str(root)],
    datas=[(str(data / name), "data") for name in (
        "catalog.json.gz", "ratings.csv.gz", "MovieLens-README.txt", "SOURCES.md",
        "russian-overviews.json.gz", "review-headlines.json", "russian-catalog.json.gz", "film-metadata.json.gz",
        "movie-media.json", "film-gallery.json", "popular-catalog.json.gz", "review-excerpts.json.gz",
    )],
    hiddenimports=["sklearn.utils._weight_vector"],
    excludes=["tkinter", "_tkinter", "pyi_splash", "cineai.legacy",
              "matplotlib", "pytest", "notebook"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CineAI-worker",
          console=True, upx=False, icon=str(root / "assets/cineai.ico"))
collect = COLLECT(exe, a.binaries, a.datas, name="CineAI-worker", strip=False, upx=False)
