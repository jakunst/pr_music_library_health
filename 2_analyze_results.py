from __future__ import annotations

import csv
from collections import Counter, defaultdict
from importlib import import_module
from pathlib import Path
from typing import Any

config = import_module("0_config")
REPORTS_DIR: Path = config.REPORTS_DIR
INPUT_CSV = REPORTS_DIR / "music_health.csv"


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(
            f"Rapport niet gevonden: {path}\n"
            "Draai eerst: python3 1_scan_library.py"
        )

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    if rows and "health_status" not in rows[0]:
        raise ValueError(
            "Dit rapport gebruikt nog de oude statussen. "
            "Draai eerst opnieuw: python3 1_scan_library.py"
        )

    return rows


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        path.write_text("", encoding="utf-8")
        return

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def folder_parts(folder: str) -> tuple[str, str]:
    parts = Path(folder).parts
    artist = parts[0] if len(parts) >= 1 else ""
    album = parts[1] if len(parts) >= 2 else ""
    return artist, album


def is_true(value: str) -> bool:
    return value.strip().casefold() in {"true", "1", "yes", "ja"}


def build_summary(rows: list[dict[str, str]], by_album: bool) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)

    for row in rows:
        artist, album = folder_parts(row.get("folder", ""))
        key = (
            (artist or "(onbekend)", album or "(geen albumsubmap)")
            if by_album
            else (artist or "(onbekend)",)
        )

        status = row.get("health_status", "UNKNOWN")
        grouped[key][status] += 1
        grouped[key]["TOTAL"] += 1

        if is_true(row.get("has_traktor_priv", "")):
            grouped[key]["TRAKTOR_PRIV"] += 1
        if is_true(row.get("has_artwork", "")):
            grouped[key]["ARTWORK"] += 1

    result: list[dict[str, Any]] = []
    for key, counts in grouped.items():
        item: dict[str, Any] = {
            "artist": key[0],
            "total": counts["TOTAL"],
            "clean": counts["CLEAN"],
            "metadata_warning": counts["METADATA_WARNING"],
            "wrong_extension": counts["WRONG_EXTENSION"],
            "audio_corrupt": counts["AUDIO_CORRUPT"],
            "issues_total": (
                counts["METADATA_WARNING"]
                + counts["WRONG_EXTENSION"]
                + counts["AUDIO_CORRUPT"]
            ),
            "traktor_priv": counts["TRAKTOR_PRIV"],
            "artwork": counts["ARTWORK"],
        }

        if by_album:
            item = {
                "artist": key[0],
                "album": key[1],
                **{name: value for name, value in item.items() if name != "artist"},
            }

        result.append(item)

    return sorted(
        result,
        key=lambda row: (
            row["audio_corrupt"],
            row["wrong_extension"],
            row["metadata_warning"],
            row["issues_total"],
        ),
        reverse=True,
    )


def remove_obsolete_reports() -> None:
    for name in (
        "error_files.csv",
        "suspect_only.csv",
        "check_only.csv",
        "suspect_files.csv",
    ):
        path = REPORTS_DIR / name
        if path.exists():
            path.unlink()


def main() -> int:
    try:
        rows = read_rows(INPUT_CSV)
    except (FileNotFoundError, ValueError) as exc:
        print(exc)
        return 1

    artist_summary = build_summary(rows, by_album=False)
    album_summary = build_summary(rows, by_album=True)

    issue_rows = [row for row in rows if row.get("health_status") != "CLEAN"]
    corrupt_rows = [row for row in rows if row.get("health_status") == "AUDIO_CORRUPT"]
    metadata_rows = [row for row in rows if row.get("health_status") == "METADATA_WARNING"]
    wrong_extension_rows = [row for row in rows if row.get("health_status") == "WRONG_EXTENSION"]

    write_csv(artist_summary, REPORTS_DIR / "artist_summary.csv")
    write_csv(album_summary, REPORTS_DIR / "album_summary.csv")
    write_csv(issue_rows, REPORTS_DIR / "library_issues.csv")
    write_csv(corrupt_rows, REPORTS_DIR / "corrupt_files.csv")
    write_csv(metadata_rows, REPORTS_DIR / "metadata_warnings.csv")
    write_csv(wrong_extension_rows, REPORTS_DIR / "wrong_extension_files.csv")

    remove_obsolete_reports()

    counts = Counter(row.get("health_status", "UNKNOWN") for row in rows)
    traktor_count = sum(is_true(row.get("has_traktor_priv", "")) for row in rows)
    artwork_count = sum(is_true(row.get("has_artwork", "")) for row in rows)
    both_count = sum(
        is_true(row.get("has_traktor_priv", ""))
        and is_true(row.get("has_artwork", ""))
        for row in rows
    )

    lines = [
        "MUSIC LIBRARY HEALTH",
        "====================",
        "",
        f"Totaal bestanden: {len(rows)}",
        "",
        "Technische gezondheid",
        "----------------------",
        f"CLEAN:              {counts['CLEAN']}",
        f"METADATA_WARNING:   {counts['METADATA_WARNING']}",
        f"WRONG_EXTENSION:    {counts['WRONG_EXTENSION']}",
        f"AUDIO_CORRUPT:      {counts['AUDIO_CORRUPT']}",
        "",
        "Informatieve kenmerken",
        "-----------------------",
        f"Traktor PRIV-tag:          {traktor_count}",
        f"Embedded artwork:          {artwork_count}",
        f"Traktor-tag én artwork:    {both_count}",
        "",
        "Albums met technische problemen",
        "-------------------------------",
    ]

    problem_albums = [row for row in album_summary if row["issues_total"] > 0]

    if not problem_albums:
        lines.append("Geen technische problemen gevonden.")
    else:
        for row in problem_albums[:20]:
            lines.append(
                f"{row['artist']} | {row['album']} | "
                f"corrupt={row['audio_corrupt']} "
                f"wrong_extension={row['wrong_extension']} "
                f"metadata_warning={row['metadata_warning']} "
                f"total={row['total']}"
            )

    overview = REPORTS_DIR / "overview.txt"
    overview.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("Analyse voltooid")
    for name in (
        "overview.txt",
        "artist_summary.csv",
        "album_summary.csv",
        "library_issues.csv",
        "corrupt_files.csv",
        "metadata_warnings.csv",
        "wrong_extension_files.csv",
    ):
        print(REPORTS_DIR / name)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
