from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import Counter
from importlib import import_module
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile

config = import_module("0_config")
LIBRARY_PATH: Path = config.LIBRARY_PATH
REPORTS_DIR: Path = config.REPORTS_DIR
FIX_LOG = REPORTS_DIR / "fix_log.csv"
OUTPUT_CSV = REPORTS_DIR / "repair_verification.csv"

CORE_TAGS = {
    "title": ("TIT2", "TITLE"),
    "artist": ("TPE1", "ARTIST"),
    "album": ("TALB", "ALBUM"),
    "track": ("TRCK", "TRACKNUMBER"),
    "date": ("TDRC", "TYER", "DATE", "YEAR"),
    "genre": ("TCON", "GENRE"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Vergelijk gerepareerde bestanden met hun backups."
    )
    parser.add_argument("--path-contains", default="")
    parser.add_argument("--duration-tolerance", type=float, default=0.25)
    return parser.parse_args()


def run(command: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)

    stdout = result.stdout.strip()
    stderr = result.stderr.strip()
    message = "\n".join(part for part in (stdout, stderr) if part)
    return result.returncode == 0, message


def probe_duration(path: Path) -> tuple[bool, float | None, str]:
    ok, output = run([
        config.FFPROBE_BIN,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(path),
    ])
    if not ok:
        return False, None, output

    try:
        payload = json.loads(output)
        return True, float(payload["format"]["duration"]), ""
    except Exception as exc:
        return False, None, f"Kon duur niet uitlezen: {exc}"


def normalize(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "text"):
        value = value.text
    if isinstance(value, (list, tuple)):
        return " | ".join(normalize(item) for item in value)
    return str(value).strip()


def extract_tag(tags: Any, keys: tuple[str, ...]) -> str:
    if not tags:
        return ""

    for key in keys:
        if key in tags:
            return normalize(tags[key])

    lowered = {str(key).casefold(): key for key in tags.keys()}
    for key in keys:
        actual = lowered.get(key.casefold())
        if actual is not None:
            return normalize(tags[actual])

    return ""


def artwork_count(audio: Any) -> int:
    if audio is None:
        return 0

    tags = getattr(audio, "tags", None)
    if tags:
        count = sum(1 for key in tags.keys() if str(key).startswith("APIC"))
        if count:
            return count

    pictures = getattr(audio, "pictures", None)
    if pictures is not None:
        try:
            return len(pictures)
        except Exception:
            pass

    return 0


def read_metadata(path: Path) -> tuple[dict[str, str], int, str]:
    try:
        audio = MutagenFile(path, easy=False)
    except Exception as exc:
        return {}, 0, str(exc)

    if audio is None:
        return {}, 0, "Mutagen herkende het bestand niet."

    tags = getattr(audio, "tags", None)
    values = {
        field: extract_tag(tags, keys)
        for field, keys in CORE_TAGS.items()
    }
    return values, artwork_count(audio), ""


def read_repairs(path_filter: str) -> list[dict[str, str]]:
    if not FIX_LOG.exists():
        raise FileNotFoundError(f"Fix-log niet gevonden: {FIX_LOG}")

    with FIX_LOG.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    latest: dict[str, dict[str, str]] = {}
    for row in rows:
        relative = row.get("relative_path", "")
        if (
            row.get("result") == "FIXED"
            and relative
            and row.get("backup_path")
            and (
                not path_filter
                or path_filter.casefold() in relative.casefold()
            )
        ):
            latest[relative] = row

    return sorted(latest.values(), key=lambda row: row["relative_path"].casefold())


def compare_one(
    row: dict[str, str],
    tolerance: float,
) -> dict[str, Any]:
    relative = row["relative_path"]
    current = LIBRARY_PATH / relative
    backup = Path(row["backup_path"])

    result: dict[str, Any] = {
        "relative_path": relative,
        "current_exists": current.exists(),
        "backup_exists": backup.exists(),
        "audio_ok": False,
        "backup_duration_s": "",
        "current_duration_s": "",
        "duration_difference_s": "",
        "duration_ok": False,
        "core_tags_equal": False,
        "missing_current_tags": "",
        "changed_tags": "",
        "backup_artwork_count": "",
        "current_artwork_count": "",
        "artwork_equal": False,
        "result": "",
        "notes": "",
    }

    if not current.exists() or not backup.exists():
        result["result"] = "FAIL"
        result["notes"] = "Huidig bestand of backup ontbreekt."
        return result

    current_ok, current_duration, current_error = probe_duration(current)
    backup_ok, backup_duration, backup_error = probe_duration(backup)
    result["audio_ok"] = current_ok

    if current_duration is not None:
        result["current_duration_s"] = round(current_duration, 3)
    if backup_duration is not None:
        result["backup_duration_s"] = round(backup_duration, 3)

    if current_duration is not None and backup_duration is not None:
        difference = abs(current_duration - backup_duration)
        result["duration_difference_s"] = round(difference, 3)
        result["duration_ok"] = difference <= tolerance

    backup_tags, backup_artwork, backup_meta_error = read_metadata(backup)
    current_tags, current_artwork, current_meta_error = read_metadata(current)

    missing = [field for field, value in current_tags.items() if not value]
    changed = [
        field for field in CORE_TAGS
        if backup_tags.get(field, "") != current_tags.get(field, "")
    ]

    result["missing_current_tags"] = " | ".join(missing)
    result["changed_tags"] = " | ".join(changed)
    result["core_tags_equal"] = not changed
    result["backup_artwork_count"] = backup_artwork
    result["current_artwork_count"] = current_artwork
    result["artwork_equal"] = backup_artwork == current_artwork

    errors = [
        message for message in (
            current_error,
            backup_error,
            backup_meta_error,
            current_meta_error,
        )
        if message
    ]
    result["notes"] = " | ".join(errors)

    # De backup is juist het oorspronkelijke corrupte bestand.
    # Als ffprobe de backup niet kan uitlezen, is dat daarom niet automatisch fout.
    # De duurcontrole telt alleen mee wanneer de backupduur beschikbaar is.
    duration_acceptable = (
        result["duration_ok"]
        if backup_duration is not None
        else True
    )

    if (
        current_ok
        and duration_acceptable
        and result["core_tags_equal"]
        and result["artwork_equal"]
    ):
        result["result"] = "PASS"
    elif (
        current_ok
        and duration_acceptable
        and result["core_tags_equal"]
    ):
        result["result"] = "REVIEW_ARTWORK"
    else:
        result["result"] = "REVIEW"

    return result


def write_report(rows: list[dict[str, Any]]) -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        OUTPUT_CSV.write_text("", encoding="utf-8")
        return

    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()

    try:
        repairs = read_repairs(args.path_contains)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1

    print(f"Te controleren reparaties: {len(repairs)}")

    results = []
    for index, row in enumerate(repairs, start=1):
        result = compare_one(row, args.duration_tolerance)
        results.append(result)
        print(
            f"[{index}/{len(repairs)}] "
            f"{result['result']:<15} {result['relative_path']}"
        )
        if result["changed_tags"]:
            print(f"  Gewijzigde tags: {result['changed_tags']}")
        if result["missing_current_tags"]:
            print(f"  Ontbrekende tags: {result['missing_current_tags']}")
        if not result["artwork_equal"]:
            print(
                f"  Artwork: {result['backup_artwork_count']} -> "
                f"{result['current_artwork_count']}"
            )

    write_report(results)

    counts = Counter(row["result"] for row in results)
    print(f"\nRapport: {OUTPUT_CSV}")
    for status in ("PASS", "REVIEW_ARTWORK", "REVIEW", "FAIL"):
        print(f"{status:<15} {counts.get(status, 0)}")

    return 0 if not counts["REVIEW"] and not counts["FAIL"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
