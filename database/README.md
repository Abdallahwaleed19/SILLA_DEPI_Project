# SILLA Database Directory

This directory provides centralized database path configuration (`database/config.py`) for all SILLA modules.

## Active SQLite Databases (Preserved in Place)
- **Active Runtime / Staging DB (`silla_staging.db`):** `modules/data_engineering/database/silla_staging.db` (used by `backend/`, `modules/nlp/`, `modules/recommendation/`, and `modules/data_science/`).
- **Pipeline Output DB (`silla.db`):** `modules/data_engineering/database/silla.db` (target of `modules/data_engineering/run_pipeline.py`).

To override the active database path, set the `SILLA_DB_PATH` environment variable.
