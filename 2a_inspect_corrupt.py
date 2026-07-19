from __future__ import annotations

import csv
import subprocess
from collections import Counter
from importlib import import_module
from pathlib import Path

config = import_module("0_config")
LIBRARY_PATH: Path = config.LIBRARY_PATH
REPORTS_DIR: Path = config.REPORTS_DIR
INPUT_CSV = REPORTS_DIR / "corrupt_files.csv"
OUTPUT_CSV = REPORTS_DIR / "corrupt_diagnostics.csv"


def run(command: list[str], timeout: int = 60) -> tuple[int, str, str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout na {timeout} seconden"


def read_header(path: Path, length: int = 64) -> str:
    try:
        with path.open("rb") as handle:
            return handle.read(length).hex(" ")
    except OSError as exc:
        return f"READ_ERROR: {exc}"


def read_source_rows() -> list[dict[str, str]]:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(
            f"Rapport niet gevonden: {INPUT_CSV}\n"
            "Draai eerst:\n"
            "  python3 1_scan_library.py\n"
            "  python3 2_analyze_results.py"
        )

    if INPUT_CSV.stat().st_size == 0:
        return []

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    return [row for row in rows if row.get("health_status") == "AUDIO_CORRUPT"]


def write_empty_report() -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_CSV.write_text("", encoding="utf-8")


def main() -> int:
    try:
        source_rows = read_source_rows()
    except FileNotFoundError as exc:
        print(exc)
        return 1

    if not source_rows:
        write_empty_report()
        print("Geen AUDIO_CORRUPT-bestanden om nader te onderzoeken.")
        print(f"Rapport: {OUTPUT_CSV}")
        return 0

    diagnostics = []

    for index, row in enumerate(source_rows, start=1):
        path = LIBRARY_PATH / row["relative_path"]
        print(f"[{index}/{len(source_rows)}] {row['relative_path']}", flush=True)

        file_rc, file_out, file_err = run(["/usr/bin/file", "-b", str(path)])

        normal_rc, normal_out, normal_err = run([
            config.FFPROBE_BIN, "-v", "error",
            "-show_entries", "format=format_name,duration:stream=codec_type,codec_name",
            "-of", "compact=p=0:nk=1",
            str(path),
        ])

        mp3_rc, mp3_out, mp3_err = run([
            config.FFPROBE_BIN, "-v", "error", "-f", "mp3",
            "-show_entries", "format=format_name,duration:stream=codec_type,codec_name",
            "-of", "compact=p=0:nk=1",
            str(path),
        ])

        wav_rc, wav_out, wav_err = run([
            config.FFPROBE_BIN, "-v", "error", "-f", "wav",
            "-show_entries", "format=format_name,duration:stream=codec_type,codec_name",
            "-of", "compact=p=0:nk=1",
            str(path),
        ])

        file_text = (file_out or file_err).lower()

        if not path.exists():
            classification = "FILE_MISSING"
        elif mp3_rc == 0:
            classification = "MP3_RECOVERABLE"
        elif wav_rc == 0:
            classification = "WAV_WRONG_EXTENSION"
        elif "wave audio" in file_text or "riff" in file_text:
            classification = "MALFORMED_WAV_OR_RIFF"
        else:
            classification = "UNREADABLE_OR_CORRUPT"

        diagnostics.append({
            "classification": classification,
            "relative_path": row["relative_path"],
            "filename": path.name,
            "size_bytes": path.stat().st_size if path.exists() else "",
            "file_command_ok": file_rc == 0,
            "file_command": file_out or file_err,
            "header_hex_64": read_header(path),
            "normal_ffprobe_ok": normal_rc == 0,
            "normal_ffprobe_result": normal_out,
            "normal_ffprobe_error": normal_err,
            "forced_mp3_ok": mp3_rc == 0,
            "forced_mp3_result": mp3_out,
            "forced_mp3_error": mp3_err,
            "forced_wav_ok": wav_rc == 0,
            "forced_wav_result": wav_out,
            "forced_wav_error": wav_err,
        })

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(diagnostics[0].keys()))
        writer.writeheader()
        writer.writerows(diagnostics)

    counts = Counter(row["classification"] for row in diagnostics)
    print("\nDiagnose voltooid")
    print(f"Rapport: {OUTPUT_CSV}")
    for name, count in counts.most_common():
        print(f"  {name:<24} {count}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
