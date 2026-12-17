"""SQLite persistence layer; this module is the only runtime data interface."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Mapping, Sequence

import cv2

from src.config import Settings
from src.preprocessing import sha256_file
from src.service import AnalysisOutcome


SCHEMA_VERSION = 2


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    """Transactional SQLite repository with parameterized queries only."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.ensure_directories()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.settings.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create or migrate the SQLite schema. Re-running is safe."""
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS test_sessions (
                    test_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    operator_label TEXT,
                    sample_label TEXT,
                    input_type TEXT NOT NULL CHECK(input_type IN ('camera', 'upload')),
                    status TEXT NOT NULL CHECK(status IN ('captured', 'processed', 'accepted', 'invalid', 'reviewed', 'review')),
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS images (
                    image_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    test_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    image_kind TEXT NOT NULL CHECK(image_kind IN ('original', 'cropped', 'annotated', 'processed')),
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    color_format TEXT NOT NULL DEFAULT 'unknown',
                    captured_at TEXT NOT NULL DEFAULT '',
                    sha256 TEXT NOT NULL,
                    UNIQUE(test_id, path),
                    FOREIGN KEY(test_id) REFERENCES test_sessions(test_id)
                );

                CREATE TABLE IF NOT EXISTS processing_runs (
                    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    test_id TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    pipeline_version TEXT NOT NULL,
                    roi_template_version TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    quality_status TEXT NOT NULL CHECK(quality_status IN ('pass', 'warning', 'fail')),
                    quality_message TEXT NOT NULL,
                    FOREIGN KEY(test_id) REFERENCES test_sessions(test_id)
                );

                CREATE TABLE IF NOT EXISTS reaction_observations (
                    observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    reagent TEXT NOT NULL CHECK(reagent IN ('anti_a', 'anti_b', 'anti_d')),
                    decision TEXT NOT NULL CHECK(decision IN ('positive', 'negative', 'invalid')),
                    score REAL NOT NULL,
                    confidence REAL NOT NULL,
                    features_json TEXT NOT NULL,
                    roi_path TEXT,
                    UNIQUE(run_id, reagent),
                    FOREIGN KEY(run_id) REFERENCES processing_runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS classification_results (
                    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL UNIQUE,
                    abo_group TEXT,
                    rh_status TEXT CHECK(rh_status IN ('positive', 'negative') OR rh_status IS NULL),
                    blood_group TEXT,
                    confidence REAL NOT NULL,
                    decision_status TEXT NOT NULL CHECK(decision_status IN ('accepted', 'review', 'invalid')),
                    FOREIGN KEY(run_id) REFERENCES processing_runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS result_reviews (
                    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    reviewer_label TEXT,
                    action TEXT NOT NULL CHECK(action IN ('accepted', 'reviewed')),
                    notes TEXT NOT NULL,
                    FOREIGN KEY(run_id) REFERENCES processing_runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS reference_sources (
                    source_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    publisher TEXT,
                    source_url TEXT,
                    accessed_at TEXT,
                    local_snapshot_path TEXT NOT NULL DEFAULT '',
                    license_notes TEXT,
                    reviewer TEXT,
                    review_status TEXT NOT NULL CHECK(review_status IN ('pending', 'approved', 'rejected')),
                    imported_at TEXT NOT NULL,
                    UNIQUE(source_url, local_snapshot_path)
                );

                CREATE TABLE IF NOT EXISTS reference_data (
                    reference_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER NOT NULL,
                    topic TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    unit TEXT,
                    notes TEXT,
                    UNIQUE(source_id, topic, key, value),
                    FOREIGN KEY(source_id) REFERENCES reference_sources(source_id)
                );

                CREATE INDEX IF NOT EXISTS idx_test_sessions_created ON test_sessions(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_test_sessions_status ON test_sessions(status);
                CREATE INDEX IF NOT EXISTS idx_runs_test ON processing_runs(test_id);
                CREATE INDEX IF NOT EXISTS idx_observations_run ON reaction_observations(run_id);
                """
            )
            image_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(images)").fetchall()
            }
            if "color_format" not in image_columns:
                connection.execute(
                    "ALTER TABLE images ADD COLUMN color_format TEXT NOT NULL DEFAULT 'unknown'"
                )
            if "captured_at" not in image_columns:
                connection.execute(
                    "ALTER TABLE images ADD COLUMN captured_at TEXT NOT NULL DEFAULT ''"
                )
            connection.execute(
                "INSERT OR IGNORE INTO schema_version(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, utc_now()),
            )

    def next_test_id(self, when: datetime | None = None) -> str:
        """Generate a human-readable local ID, collision-checked against SQLite."""
        stamp = (when or datetime.now()).strftime("%Y%m%d")
        prefix = f"BG-{stamp}-"
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT test_id FROM test_sessions WHERE test_id LIKE ? ORDER BY test_id DESC LIMIT 1",
                (f"{prefix}%",),
            ).fetchall()
        last_number = int(rows[0]["test_id"].rsplit("-", 1)[1]) if rows else 0
        return f"{prefix}{last_number + 1:04d}"

    def _relative_path(self, path: Path) -> str:
        resolved_data = self.settings.data_dir.resolve()
        resolved_path = path.resolve()
        try:
            return resolved_path.relative_to(resolved_data).as_posix()
        except ValueError as error:
            raise ValueError("Image must be stored under the configured data directory.") from error

    @staticmethod
    def _image_metadata(path: Path) -> tuple[int, int, str]:
        image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise FileNotFoundError(f"Referenced image does not exist or cannot be read: {path}")
        height, width = image.shape[:2]
        if image.ndim == 2:
            color_format = "grayscale"
        elif image.shape[2] == 3:
            color_format = "BGR"
        elif image.shape[2] == 4:
            color_format = "BGRA"
        else:
            color_format = f"{image.shape[2]}-channel"
        return width, height, color_format

    def save_analysis(
        self,
        *,
        test_id: str,
        input_type: str,
        sample_label: str,
        operator_label: str,
        notes: str,
        outcome: AnalysisOutcome,
        image_paths: Mapping[str, Path],
        roi_paths: Mapping[str, Path],
    ) -> int:
        """Persist an entire run atomically, including invalid/review audit rows."""
        if input_type not in {"camera", "upload"}:
            raise ValueError("input_type must be 'camera' or 'upload'.")
        required_images = {"original", "annotated", "processed"}
        missing = required_images - set(image_paths)
        if missing:
            raise ValueError(f"Missing required image artifacts: {sorted(missing)}")
        now = utc_now()
        classification = outcome.classification
        quality = outcome.preprocessed.quality

        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO test_sessions(
                    test_id, created_at, operator_label, sample_label, input_type, status, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    test_id,
                    now,
                    operator_label.strip() or None,
                    sample_label.strip() or None,
                    input_type,
                    classification.decision_status,
                    notes.strip() or None,
                ),
            )
            for kind, path in image_paths.items():
                width, height, color_format = self._image_metadata(path)
                connection.execute(
                    """
                    INSERT INTO images(
                        test_id, path, image_kind, width, height, color_format, captured_at, sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        test_id,
                        self._relative_path(path),
                        kind,
                        width,
                        height,
                        color_format,
                        now,
                        sha256_file(path),
                    ),
                )
            cursor = connection.execute(
                """
                INSERT INTO processing_runs(
                    test_id, started_at, completed_at, pipeline_version, roi_template_version,
                    config_json, quality_status, quality_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    test_id,
                    now,
                    now,
                    outcome.settings.pipeline_version,
                    outcome.preprocessed.roi_template_version,
                    outcome.settings.to_json(),
                    quality.status,
                    " | ".join(quality.messages),
                ),
            )
            run_id = int(cursor.lastrowid)
            for reagent in ("anti_a", "anti_b", "anti_d"):
                observation = outcome.observations[reagent]
                roi_path = roi_paths.get(reagent)
                connection.execute(
                    """
                    INSERT INTO reaction_observations(
                        run_id, reagent, decision, score, confidence, features_json, roi_path
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        reagent,
                        observation.decision,
                        observation.score,
                        observation.confidence,
                        json.dumps(observation.features, sort_keys=True),
                        self._relative_path(roi_path) if roi_path else None,
                    ),
                )
            connection.execute(
                """
                INSERT INTO classification_results(
                    run_id, abo_group, rh_status, blood_group, confidence, decision_status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    classification.abo_group,
                    classification.rh_status,
                    classification.blood_group,
                    classification.confidence,
                    classification.decision_status,
                ),
            )
        return run_id

    def list_history(
        self,
        *,
        search: str = "",
        status: str | None = None,
        blood_group: str | None = None,
        limit: int = 250,
    ) -> list[dict[str, Any]]:
        """Return newest processing run per query; filters remain entirely local."""
        clauses = ["1=1"]
        values: list[Any] = []
        if search.strip():
            clauses.append("(t.test_id LIKE ? OR t.sample_label LIKE ? OR t.operator_label LIKE ?)")
            needle = f"%{search.strip()}%"
            values.extend((needle, needle, needle))
        if status and status != "all":
            clauses.append("c.decision_status = ?")
            values.append(status)
        if blood_group and blood_group != "all":
            clauses.append("c.blood_group = ?")
            values.append(blood_group)
        values.append(limit)
        query = f"""
            SELECT t.test_id, t.created_at, t.input_type, t.sample_label, t.operator_label,
                   t.status, t.notes, p.run_id, p.pipeline_version, p.quality_status,
                   p.quality_message, c.blood_group, c.confidence, c.decision_status
            FROM test_sessions AS t
            JOIN processing_runs AS p ON p.test_id = t.test_id
            JOIN classification_results AS c ON c.run_id = p.run_id
            WHERE {' AND '.join(clauses)}
            ORDER BY t.created_at DESC, p.run_id DESC
            LIMIT ?
        """
        with self.connection() as connection:
            rows = connection.execute(query, values).fetchall()
        return [dict(row) for row in rows]

    def get_test_detail(self, test_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            header = connection.execute(
                """
                SELECT t.*, p.run_id, p.pipeline_version, p.roi_template_version,
                       p.config_json, p.quality_status, p.quality_message,
                       c.abo_group, c.rh_status, c.blood_group, c.confidence,
                       c.decision_status
                FROM test_sessions t
                JOIN processing_runs p ON p.test_id = t.test_id
                JOIN classification_results c ON c.run_id = p.run_id
                WHERE t.test_id = ?
                ORDER BY p.run_id DESC LIMIT 1
                """,
                (test_id,),
            ).fetchone()
            if header is None:
                return None
            run_id = header["run_id"]
            images = connection.execute(
                """
                SELECT image_kind, path, width, height, color_format, captured_at, sha256
                FROM images WHERE test_id = ?
                """,
                (test_id,),
            ).fetchall()
            observations = connection.execute(
                """
                SELECT reagent, decision, score, confidence, features_json, roi_path
                FROM reaction_observations WHERE run_id = ? ORDER BY reagent
                """,
                (run_id,),
            ).fetchall()
            reviews = connection.execute(
                "SELECT reviewed_at, reviewer_label, action, notes FROM result_reviews WHERE run_id = ? ORDER BY review_id",
                (run_id,),
            ).fetchall()
        result = dict(header)
        result["images"] = [dict(row) for row in images]
        result["observations"] = [
            {**dict(row), "features": json.loads(row["features_json"])} for row in observations
        ]
        result["reviews"] = [dict(row) for row in reviews]
        return result

    def add_review(
        self, test_id: str, reviewer_label: str, action: str, notes: str
    ) -> None:
        """Append a review action without modifying historic observations/results."""
        if action not in {"accepted", "reviewed"}:
            raise ValueError("Review action must be accepted or reviewed.")
        detail = self.get_test_detail(test_id)
        if detail is None:
            raise KeyError(f"Unknown test ID: {test_id}")
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO result_reviews(run_id, reviewed_at, reviewer_label, action, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (detail["run_id"], utc_now(), reviewer_label.strip() or None, action, notes.strip()),
            )
            connection.execute(
                "UPDATE test_sessions SET status = ? WHERE test_id = ?",
                ("reviewed" if action == "reviewed" else "accepted", test_id),
            )

    def reference_sources(self) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM reference_sources ORDER BY imported_at DESC, source_id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def reference_records(self, source_id: int | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT d.*, s.title AS source_title, s.review_status
            FROM reference_data d JOIN reference_sources s ON d.source_id = s.source_id
        """
        values: Sequence[Any] = ()
        if source_id is not None:
            query += " WHERE d.source_id = ?"
            values = (source_id,)
        query += " ORDER BY d.topic, d.key"
        with self.connection() as connection:
            rows = connection.execute(query, values).fetchall()
        return [dict(row) for row in rows]

    def import_reference_records(
        self, source: Mapping[str, str], records: Sequence[Mapping[str, str]]
    ) -> tuple[int, int]:
        """Import only reviewed local data and deduplicate exact record keys."""
        if source.get("review_status", "").lower() != "approved":
            raise ValueError("Only reviewer-approved reference sources can be imported.")
        required_source = ("title", "publisher", "source_url", "accessed_at", "license_notes")
        absent = [field for field in required_source if not source.get(field, "").strip()]
        if absent:
            raise ValueError(f"Reference source is missing required provenance: {', '.join(absent)}")
        with self.connection() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO reference_sources(
                    title, publisher, source_url, accessed_at, local_snapshot_path, license_notes,
                    reviewer, review_status, imported_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'approved', ?)
                """,
                (
                    source["title"].strip(),
                    source["publisher"].strip(),
                    source["source_url"].strip(),
                    source["accessed_at"].strip(),
                    source.get("local_snapshot_path", "").strip(),
                    source["license_notes"].strip(),
                    source.get("reviewer", "").strip() or None,
                    utc_now(),
                ),
            )
            source_row = connection.execute(
                """
                SELECT source_id FROM reference_sources
                WHERE source_url = ? AND local_snapshot_path = ?
                """,
                (
                    source["source_url"].strip(),
                    source.get("local_snapshot_path", "").strip(),
                ),
            ).fetchone()
            if source_row is None:
                raise RuntimeError("Could not resolve imported reference source.")
            source_id = int(source_row["source_id"])
            inserted = 0
            for record in records:
                if not all(record.get(key, "").strip() for key in ("topic", "key", "value")):
                    raise ValueError("Every reference record needs topic, key, and value.")
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO reference_data(source_id, topic, key, value, unit, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source_id,
                        record["topic"].strip(),
                        record["key"].strip(),
                        record["value"].strip(),
                        record.get("unit", "").strip() or None,
                        record.get("notes", "").strip() or None,
                    ),
                )
                inserted += int(cursor.rowcount > 0)
        return source_id, inserted

    def safe_data_path(self, relative_path: str) -> Path:
        path = (self.settings.data_dir / relative_path).resolve()
        try:
            path.relative_to(self.settings.data_dir.resolve())
        except ValueError as error:
            raise ValueError("Stored path escapes the data directory.") from error
        return path

