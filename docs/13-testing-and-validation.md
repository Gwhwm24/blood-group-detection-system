# Testing and validation

Automated tests cover decision mapping, invalid behavior, quality gates, ROI creation, SQLite transactions, CSV/PDF output, and offline import deduplication. Run them with python -m pytest.

Release validation must also use held-out prepared samples covering all eight combinations, repeat captures, lighting/focus variation, shifted cards, bubbles/reflections, disconnected-camera handling, missing files, backup/restore, and offline operation. Record known failure cases rather than claiming clinical acceptance thresholds.

