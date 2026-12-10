"""Decode bounded raster images, orient them and preserve the whole frame."""
from dataclasses import dataclass, field
from pathlib import Path
import warnings

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

from backend.core.schemas import ExtractionIssue

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 24_000_000


@dataclass
class PreparedImage:
    image: Image.Image | None = None
    metrics: dict = field(default_factory=dict)
    issues: list[ExtractionIssue] = field(default_factory=list)


def preprocess_image(image_path: Path, *, source_key: str | None = None) -> PreparedImage:
    path = Path(image_path)
    source = source_key if source_key is not None else path.as_posix()
    result = PreparedImage()

    def issue(code, message):
        result.issues.append(ExtractionIssue(source_ref=source, code=code, message=message))

    if not source.strip():
        issue("invalid_input", "source_key must not be empty")
        return result
    if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        issue("invalid_input", "Vision accepts JPEG/PNG only; SVG fixtures are not vehicle photographs")
        return result
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            issue("invalid_input", "Image is missing, not a file, or exceeds 10 MiB")
            return result
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as original:
                if original.format not in {"JPEG", "PNG"}:
                    issue("invalid_input", "Image content must be JPEG or PNG")
                    return result
                expected = "PNG" if path.suffix.lower() == ".png" else "JPEG"
                if original.format != expected:
                    issue("invalid_input", "Image content does not match the extension")
                    return result
                if original.width * original.height > MAX_PIXELS:
                    issue("invalid_input", "Image exceeds 24 million pixels")
                    return result
                if getattr(original, "n_frames", 1) != 1:
                    issue("invalid_input", "Animated images are unsupported")
                    return result
                image = ImageOps.exif_transpose(original)
                image.load()
                rgba = image.convert("RGBA")
                background = Image.new("RGBA", rgba.size, "white")
                background.alpha_composite(rgba)
                image = background.convert("RGB")
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        issue("extraction_failed", "Image could not be safely decoded")
        return result
    stats = ImageStat.Stat(image.convert("L"))
    brightness, contrast = stats.mean[0], stats.stddev[0]
    result.metrics = {"width": image.width, "height": image.height,
                      "mean_luminance": round(brightness, 3),
                      "luminance_stddev": round(contrast, 3)}
    if min(image.size) < 128:
        issue("low_quality", "Image must be at least 128 pixels on each side")
    if brightness < 15 or brightness > 245:
        issue("low_quality", "Image is extremely dark or bright")
    if contrast < 3:
        issue("low_quality", "Image is nearly uniform; usable detail cannot be established")
    if result.issues:
        return result
    # CLIP normally center-crops. Padding first keeps vehicle edges in frame.
    result.image = ImageOps.pad(image, (224, 224), method=Image.Resampling.LANCZOS,
                               color=(255, 255, 255))
    return result
