# Changelog

All notable changes to this project are documented here.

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
