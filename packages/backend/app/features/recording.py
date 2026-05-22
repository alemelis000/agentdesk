import base64
import io
import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class RecordingFrame:
    screenshot_b64: str
    timestamp: float = field(default_factory=time.time)


class RecordingSession:
    def __init__(self) -> None:
        self._active = False
        self._frames: list[RecordingFrame] = []
        self._started_at: float | None = None

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True
        self._frames.clear()
        self._started_at = time.time()
        logger.info("recording_started")

    def stop(self) -> None:
        self._active = False
        logger.info("recording_stopped", extra={"frames": len(self._frames)})

    def add_frame(self, screenshot_b64: str) -> None:
        if not self._active:
            return
        self._frames.append(RecordingFrame(screenshot_b64=screenshot_b64))

    def get_stats(self) -> dict:
        return {
            "active": self._active,
            "frame_count": len(self._frames),
            "started_at": self._started_at,
            "duration_s": round(time.time() - self._started_at, 1) if self._started_at else 0,
        }

    def export_gif(self, fps: int = 2) -> bytes:
        """Assemble captured frames into an animated GIF. Returns raw bytes."""
        try:
            from PIL import Image
        except ImportError:
            raise RuntimeError("Pillow is required for GIF export. Install it with: pip install Pillow")

        if not self._frames:
            raise ValueError("No frames recorded yet")

        images: list[Image.Image] = []
        for frame in self._frames:
            try:
                raw = base64.b64decode(frame.screenshot_b64)
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                # Cap at 1280px wide to keep GIF size reasonable
                if img.width > 1280:
                    ratio = 1280 / img.width
                    img = img.resize((1280, int(img.height * ratio)), Image.LANCZOS)
                images.append(img)
            except Exception:
                logger.exception("recording_frame_decode_error")
                continue

        if not images:
            raise ValueError("No valid frames to encode")

        buf = io.BytesIO()
        duration_ms = max(int(1000 / fps), 100)
        images[0].save(
            buf,
            format="GIF",
            save_all=True,
            append_images=images[1:],
            loop=0,
            duration=duration_ms,
            optimize=True,
        )
        return buf.getvalue()
