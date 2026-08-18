# Changelog

All notable changes to this project are documented here.

## 1.0.1 — 2026-08-18

### Fixed

- Updated duplicate detection to use the current `health_status` field and `CLEAN` / `AUDIO_CORRUPT` values.
- Prevented a stale duplicate report from remaining when no duplicate candidates are found.
- Fixed filename normalization so artist/title names beginning with a letter are not mistaken for vinyl side prefixes.
- Corrected README examples so they only document arguments supported by the current scripts.

### Cleaned

- Removed generated reports, repair backups, Python caches, and macOS metadata from the project handoff.
- Removed forward-looking feature notes so the README describes the finished project only.

## 1.0.0 — 2026-07-19

### Added

- Four explicit technical health states: `CLEAN`, `METADATA_WARNING`, `WRONG_EXTENSION`, and `AUDIO_CORRUPT`.
- Separate informational fields for Traktor private tags and embedded artwork.
- Dry-run repair workflow with timestamped backups, verification, logging, and rollback.
- Post-repair comparison of duration, core metadata, and artwork.
- Environment-variable configuration for the library path and FFmpeg binaries.
- Documentation of the difference between toolkit health checks and Roon's own corruption classification.
- MIT license and release documentation.

### Changed

- Replaced the ambiguous legacy statuses `OK`, `CHECK`, `SUSPECT`, `WARNING`, and `CORRUPT`.
- Improved repository hygiene and generated-output handling.
- Standardized the end-to-end workflow: scan → analyze → diagnose → repair → verify.

### Removed from release archive

- Virtual environment files.
- Git internals.
- Python caches.
- macOS metadata files.
- Generated reports and backups.
- Temporary re-encoded audio test files.
