from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from importlib import import_module
from pathlib import Path
from typing import Any

config = import_module("0_config")
LIBRARY_PATH: Path = config.LIBRARY_PATH
REPORTS_DIR: Path = config.REPORTS_DIR
BACKUPS_DIR: Path = config.BACKUPS_DIR
DEFAULT_INPUT = REPORTS_DIR / "corrupt_diagnostics.csv"
FIX_LOG = REPORTS_DIR / "fix_log.csv"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--path-contains", default="")
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def run(command: list[str], timeout: int = 300) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True,
            check=False, timeout=timeout
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    message = result.stderr.strip() or result.stdout.strip()
    return result.returncode == 0, message


def ffprobe_ok(path: Path, forced_mp3: bool = False) -> tuple[bool, str]:
    command = [config.FFPROBE_BIN, "-v", "error"]
    if forced_mp3:
        command += ["-f", "mp3"]
    command += ["-show_entries", "format=format_name,duration", "-of", "json", str(path)]
    return run(command)


def read_candidates(path: Path, path_filter: str) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} bestaat niet. Draai eerst python3 2a_inspect_corrupt.py"
        )
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows = [
        row for row in rows
        if row.get("classification") == "MP3_RECOVERABLE"
        and (
            not path_filter
            or path_filter.casefold() in row.get("relative_path", "").casefold()
        )
    ]
    return sorted(rows, key=lambda row: row["relative_path"].casefold())


def make_backup(source: Path, relative_path: Path, run_dir: Path) -> Path:
    backup = run_dir / relative_path
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, backup)
    return backup


def repair_file(source: Path, relative_path: Path, run_dir: Path) -> dict[str, Any]:
    log = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "relative_path": str(relative_path),
        "strategy": "FORCED_MP3_STREAM_COPY",
        "backup_path": "",
        "result": "",
        "message": "",
    }

    if not source.exists():
        log["result"] = "SKIPPED"
        log["message"] = "Bronbestand ontbreekt."
        return log

    normal_ok, _ = ffprobe_ok(source)
    if normal_ok:
        log["result"] = "SKIPPED"
        log["message"] = "Bestand is inmiddels normaal leesbaar."
        return log

    forced_ok, forced_message = ffprobe_ok(source, forced_mp3=True)
    if not forced_ok:
        log["result"] = "FAILED"
        log["message"] = f"Niet geforceerd als MP3 leesbaar: {forced_message[:400]}"
        return log

    backup = make_backup(source, relative_path, run_dir)
    log["backup_path"] = str(backup)

    with tempfile.NamedTemporaryFile(
        prefix=f".{source.stem}_repair_",
        suffix=source.suffix,
        dir=source.parent,
        delete=False,
    ) as handle:
        temp_path = Path(handle.name)

    try:
        ok, message = run([
            config.FFMPEG_BIN, "-v", "error", "-y",
            "-f", "mp3", "-i", str(source),
            "-map", "0:a:0", "-c:a", "copy",
            "-map_metadata", "0", "-id3v2_version", "3",
            str(temp_path),
        ])
        if not ok:
            log["result"] = "FAILED"
            log["message"] = f"ffmpeg mislukt: {message[:400]}"
            return log

        ok, message = ffprobe_ok(temp_path)
        if not ok:
            log["result"] = "FAILED"
            log["message"] = f"Nieuw bestand faalt verificatie: {message[:400]}"
            return log

        temp_path.replace(source)

        ok, message = ffprobe_ok(source)
        if not ok:
            shutil.copy2(backup, source)
            log["result"] = "ROLLED_BACK"
            log["message"] = f"Backup teruggezet: {message[:400]}"
            return log

        log["result"] = "FIXED"
        log["message"] = "Verliesvrij herschreven en geverifieerd."
        return log
    finally:
        if temp_path.exists():
            temp_path.unlink()


def append_log(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    FIX_LOG.parent.mkdir(parents=True, exist_ok=True)
    exists = FIX_LOG.exists()
    with FIX_LOG.open("a", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        if not exists:
            writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()

    try:
        candidates = read_candidates(args.input, args.path_contains)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1

    if args.limit > 0:
        candidates = candidates[:args.limit]

    print(f"Kandidaten: {len(candidates)}")
    for row in candidates:
        print(f"  {row['relative_path']}")

    if not args.apply:
        print("\nDRY RUN: niets gewijzigd.")
        print("Werkelijk uitvoeren met: python3 4_fix_library.py --apply")
        return 0

    run_dir = BACKUPS_DIR / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    logs = []

    for index, row in enumerate(candidates, start=1):
        relative = Path(row["relative_path"])
        print(f"[{index}/{len(candidates)}] {relative}", flush=True)
        result = repair_file(LIBRARY_PATH / relative, relative, run_dir)
        logs.append(result)
        print(f"  -> {result['result']}: {result['message']}")

    append_log(logs)

    counts: dict[str, int] = {}
    for row in logs:
        counts[row["result"]] = counts.get(row["result"], 0) + 1

    print(f"\nFix-log: {FIX_LOG}")
    for result in ("FIXED", "SKIPPED", "FAILED", "ROLLED_BACK"):
        print(f"{result:<12} {counts.get(result, 0)}")

    return 0 if not counts.get("FAILED") and not counts.get("ROLLED_BACK") else 2


if __name__ == "__main__":
    raise SystemExit(main())
