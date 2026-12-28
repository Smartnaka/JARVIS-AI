"""OpenCV camera capture and local frame inspection helper."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("jarvis.automation.vision")


class VisionEngine:
    """Provides optional local webcam snapshots and image statistics via OpenCV."""

    def __init__(self, snapshots_dir: Path) -> None:
        self.snapshots_dir = Path(snapshots_dir)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    def capture_camera_snapshot(self, camera_index: int = 0) -> tuple[bool, str, dict[str, Any]]:
        try:
            import cv2  # type: ignore
        except ImportError:
            return False, "OpenCV is not installed (pip install opencv-python).", {}

        cap = None
        try:
            cap = cv2.VideoCapture(camera_index)
            if not cap.isOpened():
                return False, f"Camera index {camera_index} could not be opened.", {}
            ret, frame = cap.read()
            if not ret or frame is None:
                return False, "Camera opened but returned no frame.", {}

            height, width = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness = float(gray.mean())
            edges = cv2.Canny(gray, 100, 200)
            edge_density = float((edges > 0).mean())

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = self.snapshots_dir / f"camera_{ts}.jpg"
            cv2.imwrite(str(out_path), frame)

            stats = {
                "path": str(out_path),
                "width": int(width),
                "height": int(height),
                "brightness": round(brightness, 1),
                "edge_density": round(edge_density, 4),
            }
            return True, f"Camera snapshot saved to {out_path} ({width}x{height}, brightness={brightness:.1f})", stats
        except Exception as exc:
            logger.warning("OpenCV capture failed: %s", exc)
            return False, f"Camera capture error: {exc}", {}
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
