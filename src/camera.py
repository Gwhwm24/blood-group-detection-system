"""Small OpenCV camera adapter used by the local Streamlit interface."""

from __future__ import annotations

from dataclasses import dataclass
import time

import cv2
import numpy as np

from src.config import Settings


class CameraUnavailableError(RuntimeError):
    """Raised when the configured USB camera cannot deliver a real frame."""


@dataclass
class Camera:
    """Explicitly managed camera session; never fabricates a frame or result."""

    settings: Settings
    index: int | None = None
    _capture: cv2.VideoCapture | None = None

    def open(self) -> None:
        if self._capture is not None and self._capture.isOpened():
            return
        camera_index = self.settings.camera_index if self.index is None else self.index
        self._capture = cv2.VideoCapture(camera_index)
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.settings.requested_frame_width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.settings.requested_frame_height)
        if not self._capture.isOpened():
            self.close()
            raise CameraUnavailableError(
                f"Camera {camera_index} is unavailable. Check its connection, permissions, "
                "or use local image upload."
            )

    def read(self) -> np.ndarray:
        self.open()
        assert self._capture is not None
        okay, frame = self._capture.read()
        if not okay or frame is None or frame.size == 0:
            raise CameraUnavailableError(
                "The camera opened but did not return a usable frame. Check whether another "
                "application is using it."
            )
        return frame

    def capture_after_countdown(self, seconds: int | None = None) -> np.ndarray:
        delay = self.settings.capture_countdown_seconds if seconds is None else seconds
        if delay < 0:
            raise ValueError("Countdown cannot be negative.")
        if delay:
            time.sleep(delay)
        return self.read()

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def __enter__(self) -> "Camera":
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def read_camera_frame(settings: Settings, camera_index: int | None = None) -> np.ndarray:
    """Open, capture one preview frame, and release the local device."""
    with Camera(settings, camera_index) as camera:
        return camera.read()

