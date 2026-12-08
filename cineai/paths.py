"""Shared resource locations for source runs and PyInstaller builds."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ASSETS = ROOT / "assets"
MOVIELENS_PACK_NAME = "movielens-32m.npz"


def movielens_pack_path(storage: Path) -> Path:
    local_pack = storage / MOVIELENS_PACK_NAME
    if local_pack.is_file() or not getattr(sys, "frozen", False):
        return local_pack
    # Tauri starts the packaged worker one directory below the application.
    return Path(sys.executable).resolve().parent.parent / MOVIELENS_PACK_NAME
