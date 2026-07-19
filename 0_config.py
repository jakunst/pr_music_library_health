"""Central configuration for the Music Library Health toolkit."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent

# Set MUSIC_LIBRARY_PATH in your shell to avoid editing this file. The fallback
# below matches the ROCK share used during development.
DEFAULT_LIBRARY_PATH = (
    "/Volumes/Data/Storage/"
    "KUNST_ESD310C_TS1TESD310C_7B2682ACI167887E0004_DA5D-2966-p1/"
    "iTunes Music"
)
LIBRARY_PATH = Path(os.environ.get("MUSIC_LIBRARY_PATH", DEFAULT_LIBRARY_PATH)).expanduser()

REPORTS_DIR = PROJECT_DIR / "2_reports"
BACKUPS_DIR = PROJECT_DIR / "4_backups"

SUPPORTED_EXTENSIONS = {".mp3"}

FFPROBE_BIN = os.environ.get("FFPROBE_BIN", "ffprobe")
FFMPEG_BIN = os.environ.get("FFMPEG_BIN", "ffmpeg")
