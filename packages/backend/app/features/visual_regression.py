"""Visual regression baseline management.

Saves golden screenshots per (url, name) key under .agentdesk/baselines/.
Compares new screenshots against the baseline and returns a pixel diff image.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def _url_key(url: str, name: str | None = None) -> str:
    slug = hashlib.md5(url.encode()).hexdigest()[:12]
    label = (name or url.split("?")[0].rstrip("/").split("/")[-1] or "root")[:40]
    label = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)
    return f"{label}_{slug}"


class VisualRegressionManager:
    def __init__(self, workspace_dir: Path) -> None:
        self._baselines_dir = workspace_dir / ".agentdesk" / "baselines"
        self._baselines_dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self._baselines_dir / "index.json"
        self._index: dict[str, dict] = self._load_index()

    def _load_index(self) -> dict:
        if self._index_path.exists():
            try:
                return json.loads(self._index_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save_index(self) -> None:
        self._index_path.write_text(json.dumps(self._index, indent=2), encoding="utf-8")

    def _png_path(self, key: str) -> Path:
        return self._baselines_dir / f"{key}.png"

    def list_baselines(self) -> list[dict]:
        return [
            {"key": k, "url": v.get("url", ""), "name": v.get("name", ""), "saved_at": v.get("saved_at", "")}
            for k, v in self._index.items()
        ]

    def save_baseline(self, url: str, screenshot_b64: str, name: str | None = None) -> dict:
        """Save a screenshot as the golden baseline for this URL."""
        key = _url_key(url, name)
        # Strip data URI prefix if present
        raw_b64 = screenshot_b64.split(",", 1)[-1] if "," in screenshot_b64 else screenshot_b64
        self._png_path(key).write_bytes(base64.b64decode(raw_b64))
        import time
        entry = {"url": url, "name": name or key, "saved_at": str(time.time())}
        self._index[key] = entry
        self._save_index()
        logger.info("visual_regression_baseline_saved", extra={"key": key, "url": url})
        return {"key": key, **entry}

    def delete_baseline(self, key: str) -> bool:
        if key not in self._index:
            return False
        self._png_path(key).unlink(missing_ok=True)
        del self._index[key]
        self._save_index()
        return True

    def compare(self, url: str, screenshot_b64: str, name: str | None = None, threshold: float = 0.02) -> dict:
        """
        Compare screenshot against baseline. Returns diff stats and a diff image.
        threshold: fraction of pixels allowed to differ before flagging as regression (0.02 = 2%).
        """
        key = _url_key(url, name)
        baseline_path = self._png_path(key)

        if not baseline_path.exists():
            return {
                "status": "no_baseline",
                "key": key,
                "message": f"No baseline for key '{key}'. Call save_baseline first.",
            }

        try:
            from PIL import Image, ImageChops, ImageFilter
        except ImportError:
            return {"status": "error", "message": "Pillow not installed — pip install pillow"}

        raw_b64 = screenshot_b64.split(",", 1)[-1] if "," in screenshot_b64 else screenshot_b64
        current = Image.open(io.BytesIO(base64.b64decode(raw_b64))).convert("RGB")
        baseline = Image.open(baseline_path).convert("RGB")

        # Resize to same dimensions if different (responsive change)
        if current.size != baseline.size:
            current = current.resize(baseline.size, Image.LANCZOS)

        diff = ImageChops.difference(baseline, current)
        # Amplify diff for visibility
        import numpy as np
        diff_arr = np.array(diff)
        total_pixels = diff_arr.shape[0] * diff_arr.shape[1]
        changed_pixels = int(np.any(diff_arr > 10, axis=2).sum())
        changed_fraction = changed_pixels / total_pixels if total_pixels > 0 else 0.0

        # Build highlighted diff image: grey baseline + red highlights on changed areas
        highlight = Image.fromarray(diff_arr * 8).convert("RGB")
        buf = io.BytesIO()
        highlight.save(buf, format="PNG")
        diff_b64 = f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

        regression = changed_fraction > threshold
        return {
            "status": "regression" if regression else "ok",
            "key": key,
            "changed_pixels": changed_pixels,
            "total_pixels": total_pixels,
            "changed_fraction": round(changed_fraction, 4),
            "threshold": threshold,
            "diff_image": diff_b64,
            "message": (
                f"Regression detected: {changed_pixels} pixels changed ({changed_fraction:.1%})"
                if regression
                else f"No regression: {changed_pixels} pixels changed ({changed_fraction:.1%})"
            ),
        }
