from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from importlib import import_module
from pathlib import Path
from typing import Any

from mutagen.id3 import ID3, ID3NoHeaderError

config = import_module("0_config")

LIBRARY_PATH: Path = config.LIBRARY_PATH
REPORTS_DIR: Path = config.REPORTS_DIR
SUPPORTED_EXTENSIONS: set[str] = {
    extension.lower() for extension in config.SUPPORTED_EXTENSIONS
}
FFPROBE_BIN: str = config.FFPROBE_BIN

HEALTH_STATUSES = (
    "CLEAN",
    "METADATA_WARNING",
    "WRONG_EXTENSION",
    "AUDIO_CORRUPT",
)


def inventory_audio_files() -> list[Path]:
    print(f"Bibliotheek inventariseren:\n{LIBRARY_PATH}", flush=True)
    started = time.monotonic()

    command = ["/usr/bin/find", str(LIBRARY_PATH), "-type", "f", "-print0"]
    result = subprocess.run(command, capture_output=True, check=False)

    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Inventarisatie mislukt:\n{error}")

    paths: list[Path] = []
    for raw_path in result.stdout.split(b"\0"):
        if not raw_path:
            continue

        path = Path(raw_path.decode("utf-8", errors="surrogateescape"))

        if path.name.startswith("._"):
            continue

        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            paths.append(path)

    paths.sort(key=lambda item: str(item).casefold())

    elapsed = time.monotonic() - started
    print(
        f"Inventarisatie voltooid: {len(paths)} bestanden "
        f"in {elapsed:.1f} seconden.\n",
        flush=True,
    )
    return paths


def run_ffprobe(path: Path) -> tuple[bool, dict[str, Any], str]:
    command = [
        FFPROBE_BIN,
        "-v", "error",
        "-show_entries",
        (
            "format=format_name,duration,bit_rate:"
            "stream=index,codec_type,codec_name,sample_rate,channels"
        ),
        "-of", "json",
        str(path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except FileNotFoundError:
        raise RuntimeError(
            "ffprobe is niet gevonden. Controleer met: which ffprobe"
        ) from None
    except subprocess.TimeoutExpired:
        return False, {}, "ffprobe timeout na 60 seconden"

    if result.returncode != 0:
        return False, {}, result.stderr.strip()

    try:
        return True, json.loads(result.stdout), ""
    except json.JSONDecodeError as exc:
        return False, {}, f"Ongeldige ffprobe-output: {exc}"


def detect_file_signature(path: Path) -> str:
    try:
        with path.open("rb") as handle:
            header = handle.read(16)
    except OSError:
        return "unreadable"

    if header.startswith(b"RIFF"):
        return "wav"
    if header.startswith(b"FORM"):
        return "aiff"
    if header.startswith(b"fLaC"):
        return "flac"
    if header.startswith(b"OggS"):
        return "ogg"
    if header.startswith(b"ID3"):
        return "id3/mp3"
    if len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0:
        return "mp3"
    return "unknown"


def inspect_id3(path: Path) -> dict[str, Any]:
    details: dict[str, Any] = {
        "id3_version": "",
        "has_artwork": False,
        "artwork_count": 0,
        "has_traktor_priv": False,
        "priv_tags": "",
        "id3_error": "",
    }

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        return details
    except Exception as exc:
        details["id3_error"] = str(exc)
        return details

    details["id3_version"] = ".".join(str(part) for part in tags.version)

    artwork = tags.getall("APIC")
    details["has_artwork"] = bool(artwork)
    details["artwork_count"] = len(artwork)

    private_owners: list[str] = []
    for frame in tags.getall("PRIV"):
        owner = (getattr(frame, "owner", "") or "").strip()
        private_owners.append(owner)
        if "TRAKTOR" in owner.upper():
            details["has_traktor_priv"] = True

    details["priv_tags"] = " | ".join(private_owners)
    return details


def first_audio_stream(probe: dict[str, Any]) -> dict[str, Any]:
    for stream in probe.get("streams", []):
        if stream.get("codec_type") == "audio":
            return stream
    return {}


def embedded_picture_stream_count(probe: dict[str, Any]) -> int:
    return sum(
        1
        for stream in probe.get("streams", [])
        if stream.get("codec_type") == "video"
    )


def determine_health_status(row: dict[str, Any]) -> str:
    if not row["ffprobe_ok"]:
        if row["detected_signature"] in {"wav", "aiff", "flac", "ogg"}:
            return "WRONG_EXTENSION"
        return "AUDIO_CORRUPT"

    if row["id3_error"]:
        return "METADATA_WARNING"

    return "CLEAN"


def scan_file(path: Path) -> dict[str, Any]:
    ffprobe_ok, probe, ffprobe_error = run_ffprobe(path)
    signature = detect_file_signature(path)
    id3 = inspect_id3(path)

    audio = first_audio_stream(probe)
    file_format = probe.get("format", {})

    try:
        size_bytes: int | str = path.stat().st_size
    except OSError:
        size_bytes = ""

    row: dict[str, Any] = {
        "health_status": "",
        "relative_path": str(path.relative_to(LIBRARY_PATH)),
        "folder": str(path.parent.relative_to(LIBRARY_PATH)),
        "filename": path.name,
        "size_bytes": size_bytes,
        "extension": path.suffix.lower(),
        "detected_signature": signature,
        "ffprobe_ok": ffprobe_ok,
        "ffprobe_error": ffprobe_error,
        "ffprobe_format": file_format.get("format_name", ""),
        "duration_seconds": file_format.get("duration", ""),
        "bit_rate": file_format.get("bit_rate", ""),
        "codec": audio.get("codec_name", ""),
        "sample_rate": audio.get("sample_rate", ""),
        "channels": audio.get("channels", ""),
        "id3_version": id3["id3_version"],
        "has_artwork": id3["has_artwork"],
        "artwork_count": id3["artwork_count"],
        "ffprobe_picture_streams": embedded_picture_stream_count(probe),
        "has_traktor_priv": id3["has_traktor_priv"],
        "priv_tags": id3["priv_tags"],
        "id3_error": id3["id3_error"],
    }

    row["health_status"] = determine_health_status(row)
    return row


def failure_row(path: Path, exc: Exception) -> dict[str, Any]:
    return {
        "health_status": "AUDIO_CORRUPT",
        "relative_path": str(path.relative_to(LIBRARY_PATH)),
        "folder": str(path.parent.relative_to(LIBRARY_PATH)),
        "filename": path.name,
        "size_bytes": "",
        "extension": path.suffix.lower(),
        "detected_signature": "unknown",
        "ffprobe_ok": False,
        "ffprobe_error": f"Onverwachte fout: {exc}",
        "ffprobe_format": "",
        "duration_seconds": "",
        "bit_rate": "",
        "codec": "",
        "sample_rate": "",
        "channels": "",
        "id3_version": "",
        "has_artwork": False,
        "artwork_count": 0,
        "ffprobe_picture_streams": 0,
        "has_traktor_priv": False,
        "priv_tags": "",
        "id3_error": "",
    }


def write_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        output_path.write_text("", encoding="utf-8")
        return

    with output_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    if not LIBRARY_PATH.exists():
        print(
            f"Bibliotheekpad bestaat niet of de ROCK-share is niet gekoppeld:\n"
            f"{LIBRARY_PATH}",
            file=sys.stderr,
        )
        return 1

    try:
        files = inventory_audio_files()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if not files:
        print("Geen ondersteunde audiobestanden gevonden.", file=sys.stderr)
        return 1

    rows: list[dict[str, Any]] = []
    started = time.monotonic()
    total = len(files)

    print("Analyse gestart.\n", flush=True)

    for index, path in enumerate(files, start=1):
        elapsed = time.monotonic() - started
        average = elapsed / index if index else 0
        remaining = average * (total - index)

        print(
            f"[{index:>6}/{total}] ETA {remaining / 60:>6.1f} min | {path.name}",
            flush=True,
        )

        try:
            row = scan_file(path)
        except Exception as exc:
            row = failure_row(path, exc)

        rows.append(row)

    full_report = REPORTS_DIR / "music_health.csv"
    issues_report = REPORTS_DIR / "library_issues.csv"

    write_csv(rows, full_report)

    issue_rows = [
        row for row in rows
        if row["health_status"] != "CLEAN"
    ]
    write_csv(issue_rows, issues_report)

    counts: dict[str, int] = {}
    for row in rows:
        status = str(row["health_status"])
        counts[status] = counts.get(status, 0) + 1

    traktor_count = sum(bool(row["has_traktor_priv"]) for row in rows)
    artwork_count = sum(bool(row["has_artwork"]) for row in rows)
    both_count = sum(
        bool(row["has_traktor_priv"]) and bool(row["has_artwork"])
        for row in rows
    )

    print("\nScan voltooid", flush=True)
    print(f"Duur: {(time.monotonic() - started) / 60:.1f} minuten", flush=True)
    print(f"Volledig rapport: {full_report}", flush=True)
    print(f"Probleemrapport: {issues_report}", flush=True)

    print("\nTechnische gezondheid:", flush=True)
    for status in HEALTH_STATUSES:
        print(f"  {status:<20} {counts.get(status, 0)}", flush=True)

    print("\nInformatieve kenmerken:", flush=True)
    print(f"  {'TRAKTOR_PRIV':<20} {traktor_count}", flush=True)
    print(f"  {'EMBEDDED_ARTWORK':<20} {artwork_count}", flush=True)
    print(f"  {'TRAKTOR_AND_ARTWORK':<20} {both_count}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
