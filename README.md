# Music Library Health

A cautious Python toolkit for scanning, diagnosing, repairing, and verifying MP3 files in a music library, including libraries mounted from a Roon ROCK server.

The toolkit separates **technical audio health** from harmless metadata characteristics such as embedded artwork or Traktor `PRIV` tags.

## What it does

The workflow consists of six steps:

1. Scan all supported files with `ffprobe` and Mutagen.
2. Summarize health states and metadata characteristics.
3. Diagnose files that appear corrupt or have the wrong extension.
4. Find likely duplicate candidates.
5. Repair only explicitly classified recoverable MP3 files, with backups and rollback.
6. Verify repaired files against their backups.

## Health statuses

| Status | Meaning |
|---|---|
| `CLEAN` | Audio is readable and no ID3 parsing error was found. |
| `METADATA_WARNING` | Audio is readable, but ID3 metadata could not be parsed cleanly. |
| `WRONG_EXTENSION` | File contents do not match the `.mp3` extension. |
| `AUDIO_CORRUPT` | `ffprobe` cannot read the file normally. |

The following fields are informative and do not make a file corrupt by themselves:

- `has_traktor_priv`
- `has_artwork`
- `artwork_count`
- `priv_tags`
- `id3_version`

## Requirements

- macOS or another Unix-like system
- Python 3.10 or newer
- FFmpeg, providing both `ffmpeg` and `ffprobe`

On macOS with Homebrew:

```bash
brew install ffmpeg
```

Create a virtual environment and install Python dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Check the external tools:

```bash
ffmpeg -version
ffprobe -version
```

## Configure the library path

The preferred approach is to set an environment variable:

```bash
export MUSIC_LIBRARY_PATH="/Volumes/Data/Storage/your-storage-id/iTunes Music"
```

You may also edit the fallback path in `0_config.py`.

For a ROCK SMB share, first mount it in Finder. Terminal scripts must use the mounted macOS path beginning with `/Volumes/...`; an `smb://...` URL is not a shell path.

Optional overrides:

```bash
export FFPROBE_BIN="ffprobe"
export FFMPEG_BIN="ffmpeg"
```

## Standard workflow

### 1. Scan

```bash
python3 -u 1_scan_library.py
```

Outputs:

- `2_reports/music_health.csv`
- `2_reports/library_issues.csv`

### 2. Analyze

```bash
python3 2_analyze_results.py
```

Creates summaries and issue-specific reports such as:

- `overview.txt`
- `artist_summary.csv`
- `album_summary.csv`
- `corrupt_files.csv`
- `wrong_extension_files.csv`
- `metadata_warnings.csv`

### 3. Diagnose corrupt files

```bash
python3 2a_inspect_corrupt.py
```

Filter to a folder, artist, album, or filename:

```bash
python3 2a_inspect_corrupt.py --path-contains "Efdemin"
```

The main output is:

- `2_reports/corrupt_diagnostics.csv`

### 4. Find duplicate candidates

```bash
python3 3_find_duplicate_candidates.py
```

Output:

- `2_reports/duplicate_candidates.csv`

Candidates are not automatically deleted.

### 5. Repair recoverable MP3 files

Always start with a dry run:

```bash
python3 4_fix_library.py
```

Limit the selection when testing:

```bash
python3 4_fix_library.py --path-contains "Efdemin" --limit 1
```

Apply the repair only after reviewing the candidates:

```bash
python3 4_fix_library.py --apply --path-contains "Efdemin" --limit 1
```

The repair script:

- processes only `MP3_RECOVERABLE` rows;
- creates a timestamped backup under `4_backups/`;
- performs a lossless MP3 stream rewrite;
- verifies the new file with `ffprobe`;
- restores the backup automatically if final verification fails;
- appends the outcome to `2_reports/fix_log.csv`.

### 6. Verify repairs

```bash
python3 5_verify_repairs.py
```

Optional filter:

```bash
python3 5_verify_repairs.py --path-contains "Efdemin"
```

Output:

- `2_reports/repair_verification.csv`

## Roon compatibility caveat

A file can be fully readable by `ffprobe` and decode successfully with FFmpeg while Roon still labels it **Corrupt**. Roon appears to apply additional validation or may retain library state in its database. Therefore:

- `CLEAN` means the file passed this toolkit's technical checks;
- it does not guarantee that every Roon version accepts the file;
- test a newly re-encoded copy in Roon before replacing an original file;
- after replacing files, trigger a Roon rescan when needed.

A dedicated Roon compatibility analyzer is planned for a future release.

## Safety principles

- Scanning and analysis are read-only.
- Repairs default to dry-run mode.
- Original files are backed up before modification.
- Automatic repair is limited to the recoverable classification.
- Duplicate candidates are never deleted automatically.
- Keep a separate backup of the complete music library.

## Project structure

```text
pr_music_library_health/
├── 0_config.py
├── 1_scan_library.py
├── 2_analyze_results.py
├── 2a_inspect_corrupt.py
├── 3_find_duplicate_candidates.py
├── 4_fix_library.py
├── 5_verify_repairs.py
├── 2_reports/
├── 4_backups/
├── requirements.txt
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## License

MIT. See `LICENSE`.
