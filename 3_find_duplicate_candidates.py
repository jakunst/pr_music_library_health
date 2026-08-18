from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from importlib import import_module
from pathlib import Path
from typing import Any

config = import_module("0_config")

REPORTS_DIR: Path = config.REPORTS_DIR
INPUT_CSV = REPORTS_DIR / "music_health.csv"
OUTPUT_CSV = REPORTS_DIR / "duplicate_candidates.csv"


def normalize_text(value: str) -> str:
    """
    Normaliseert bestandsnamen voor vergelijking.

    Voorbeelden:
    - "01 Angel.mp3" -> "angel"
    - "11 (Exchange).mp3" -> "exchange"
    - "[F1] Dexter.mp3" -> "dexter"
    """
    stem = Path(value).stem

    # Unicode-accenten normaliseren.
    stem = unicodedata.normalize("NFKD", stem)
    stem = "".join(ch for ch in stem if not unicodedata.combining(ch))

    # Tracknummers en vinylnotaties aan het begin verwijderen.
    patterns = [
        r"^\s*\d{1,3}\s*[-._)]*\s*",          # 01 Angel
        r"^\s*\[[A-Z0-9]+\]\s*",              # [F1] Dexter
        r"^\s*\([A-Z0-9]+\)\s*",              # (B1) Tempura
        r"^\s*[A-Z]\d+\s*[-._)]*\s*",          # A1 Track
    ]

    for pattern in patterns:
        stem = re.sub(pattern, "", stem, flags=re.IGNORECASE)

    # Alleen letters en cijfers behouden voor robuuste vergelijking.
    stem = re.sub(r"[^a-z0-9]+", " ", stem.lower()).strip()
    return re.sub(r"\s+", " ", stem)


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} bestaat niet.\n"
            "Draai eerst: python3 -u 1_scan_library.py"
        )

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def choose_recommendation(group: list[dict[str, str]]) -> str:
    statuses = {row.get("health_status", "") for row in group}

    if "AUDIO_CORRUPT" in statuses and "CLEAN" in statuses:
        return "REVIEW_BAD_DUPLICATE"

    if len({row.get("size_bytes", "") for row in group}) == 1:
        return "POSSIBLE_EXACT_DUPLICATE"

    return "REVIEW_DUPLICATE"


def main() -> int:
    rows = read_rows(INPUT_CSV)

    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)

    for row in rows:
        folder = row.get("folder", "")
        filename = row.get("filename", "")
        normalized = normalize_text(filename)

        if normalized:
            grouped[(folder, normalized)].append(row)

    output_rows: list[dict[str, Any]] = []
    group_id = 0

    for (folder, normalized_name), group in grouped.items():
        if len(group) < 2:
            continue

        group_id += 1
        recommendation = choose_recommendation(group)

        for row in sorted(group, key=lambda item: item.get("filename", "").lower()):
            output_rows.append({
                "group_id": group_id,
                "recommendation": recommendation,
                "folder": folder,
                "normalized_name": normalized_name,
                "filename": row.get("filename", ""),
                "health_status": row.get("health_status", ""),
                "size_bytes": row.get("size_bytes", ""),
                "duration_seconds": row.get("duration_seconds", ""),
                "bit_rate": row.get("bit_rate", ""),
                "codec": row.get("codec", ""),
                "ffprobe_error": row.get("ffprobe_error", ""),
                "relative_path": row.get("relative_path", ""),
            })

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    if output_rows:
        with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(output_rows[0].keys()))
            writer.writeheader()
            writer.writerows(output_rows)
    else:
        OUTPUT_CSV.write_text("", encoding="utf-8")

    bad_duplicate_groups = len({
        row["group_id"]
        for row in output_rows
        if row["recommendation"] == "REVIEW_BAD_DUPLICATE"
    })

    all_groups = len({row["group_id"] for row in output_rows})

    print("Duplicate-analyse voltooid")
    print(f"Groepen gevonden: {all_groups}")
    print(f"Groepen met goede én corrupte versie: {bad_duplicate_groups}")
    print(f"Rapport: {OUTPUT_CSV}")
    print("\nEr zijn geen bestanden gewijzigd.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
