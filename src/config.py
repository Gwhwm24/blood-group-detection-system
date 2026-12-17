"""Central, versioned configuration for the offline prototype."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    """All processing thresholds live here, outside the dashboard."""

    project_root: Path = PROJECT_ROOT
    pipeline_version: str = "1.0.0"
    config_version: str = "1.0.0"
    roi_template_version: str = "fixed-three-zone-v1"
    camera_index: int = 0
    requested_frame_width: int = 1280
    requested_frame_height: int = 720
    capture_countdown_seconds: int = 3
    min_image_width: int = 360
    min_image_height: int = 240
    min_brightness: float = 28.0
    max_brightness: float = 228.0
    min_focus_variance: float = 10.0
    warning_focus_variance: float = 30.0
    positive_threshold: float = 0.58
    negative_threshold: float = 0.38
    review_confidence_threshold: float = 0.60
    # x, y, width, height expressed as fractions of the complete card image.
    roi_template: dict[str, tuple[float, float, float, float]] = field(
        default_factory=lambda: {
            "anti_a": (0.05, 0.22, 0.27, 0.56),
            "anti_b": (0.365, 0.22, 0.27, 0.56),
            "anti_d": (0.68, 0.22, 0.27, 0.56),
        }
    )

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "blood_group.db"

    @property
    def raw_images_dir(self) -> Path:
        return self.data_dir / "raw_images"

    @property
    def processed_images_dir(self) -> Path:
        return self.data_dir / "processed_images"

    @property
    def reference_imports_dir(self) -> Path:
        return self.data_dir / "reference_imports"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def log_dir(self) -> Path:
        return self.project_root / "logs"

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.raw_images_dir,
            self.processed_images_dir,
            self.reference_imports_dir,
            self.exports_dir,
            self.log_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def to_json(self) -> str:
        """Return the exact serializable settings captured with each run."""
        values: dict[str, Any] = asdict(self)
        values["project_root"] = str(self.project_root)
        return json.dumps(values, sort_keys=True)


DEFAULT_SETTINGS = Settings()
DISCLAIMER = (
    "Educational/research prototype only. This result is not a medical diagnosis "
    "and must not be used for patient-care decisions. Confirm results using an "
    "approved laboratory method."
)

