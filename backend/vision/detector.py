"""Experimental CLIP image classification, not damage localization or appraisal."""
from functools import lru_cache
import logging
import math
from pathlib import Path
from typing import Protocol

from PIL import Image

from backend.core.evidence_store import make_evidence_id
from backend.core.schemas import Evidence, ExtractionIssue, ExtractionResult
from backend.vision.preprocessing import preprocess_image

logger = logging.getLogger(__name__)
MODEL_ID = "openai/clip-vit-base-patch32"
MODEL_REVISION = "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"
RELEVANCE = [
    "a photograph of a car or a close-up of a car body panel",
    "a photograph of a document or a screenshot",
    "a photograph of something other than a vehicle",
]
DAMAGE = [
    "a photograph of a car with a dented body panel",
    "a photograph of a car with scratched paint",
    "a photograph of a car with broken glass or a broken light",
    "a photograph of a car with a damaged bumper",
    "a photograph of a car with no clearly visible exterior damage",
]
LABELS = ["dent", "scratch", "broken_glass_or_light", "bumper_damage", "no_clear_damage"]
# Prototype abstention thresholds: not tuned or validated on a damage benchmark.
MIN_RELEVANCE = 0.60
MIN_DAMAGE_SCORE = 0.40
MIN_MARGIN = 0.10


class ImageScorer(Protocol):
    model_id: str
    revision: str

    def score(self, image: Image.Image, prompts: list[str]) -> list[float]: ...


class ClipScorer:
    model_id = MODEL_ID
    revision = MODEL_REVISION

    def __init__(self, *, cache_dir: str | None = None, allow_download: bool = False):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        options = dict(revision=self.revision, cache_dir=cache_dir,
                       local_files_only=not allow_download)
        self.processor = CLIPProcessor.from_pretrained(self.model_id, use_fast=False, **options)
        self.model = CLIPModel.from_pretrained(self.model_id, **options).to("cpu").eval()

    def score(self, image: Image.Image, prompts: list[str]) -> list[float]:
        inputs = self.processor(text=prompts, images=image, return_tensors="pt", padding=True)
        with self.torch.inference_mode():
            logits = self.model(**inputs).logits_per_image
            return logits.softmax(dim=-1)[0].tolist()


@lru_cache(maxsize=1)
def _local_scorer(cache_dir: str | None, allow_download: bool = False) -> ClipScorer:
    return ClipScorer(cache_dir=cache_dir, allow_download=allow_download)


def _validate_scores(scores, count):
    if len(scores) != count or any(
        isinstance(s, bool) or not isinstance(s, (int, float))
        or not math.isfinite(s) or not 0 <= s <= 1 for s in scores
    ) or not math.isclose(sum(scores), 1.0, abs_tol=1e-4):
        raise ValueError("Model returned invalid normalized scores")


def analyze_image(
    image_path: Path, *, source_key: str | None = None,
    cache_dir: str | None = None, scorer: ImageScorer | None = None,
    allow_download: bool = False,
) -> ExtractionResult:
    """Return measured image quality and tentative model findings.

    Default execution loads real cached weights, never mock predictions and never
    silently downloads. The scorer parameter supports isolated unit tests.
    """
    source = source_key if source_key is not None else Path(image_path).as_posix()
    prepared = preprocess_image(image_path, source_key=source)
    result = ExtractionResult(issues=prepared.issues)
    if prepared.metrics:
        result.evidences.append(Evidence(
            evidence_id=make_evidence_id("image", source, "quality"),
            source_type="image", source_ref=source,
            claim="Measured image dimensions and luminance statistics.",
            confidence=1.0,
            attributes={**prepared.metrics, "confidence_basis": "deterministic_pixel_measurements",
                        "quality_gate_passed": prepared.image is not None},
        ))
    if prepared.image is None:
        return result
    try:
        model = scorer if scorer is not None else _local_scorer(cache_dir, allow_download)
        relevance = model.score(prepared.image, RELEVANCE)
        _validate_scores(relevance, len(RELEVANCE))
        metadata = {
            "model_id": model.model_id, "model_revision": model.revision,
            "confidence_basis": "uncalibrated_clip_softmax_over_fixed_prompts",
            "requires_human_review": True, "experimental": True,
        }
        result.evidences.append(Evidence(
            evidence_id=make_evidence_id("image", source, "vehicle-relevance"),
            source_type="image", source_ref=source,
            claim="CLIP vehicle-image prompt similarity; vehicle presence is not verified.",
            confidence=float(relevance[0]),
            attributes={**metadata, "prompts": RELEVANCE, "scores": relevance,
                        "vehicle_relevance_score": relevance[0]},
        ))
        if relevance[0] < MIN_RELEVANCE:
            result.issues.append(ExtractionIssue(source_ref=source, code="low_quality",
                message="Model could not establish vehicle relevance; damage analysis withheld"))
            return result
        scores = model.score(prepared.image, DAMAGE)
        _validate_scores(scores, len(DAMAGE))
        ranking = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
        best, second = ranking[:2]
        margin = scores[best] - scores[second]
        if scores[best] < MIN_DAMAGE_SCORE or margin < MIN_MARGIN:
            result.issues.append(ExtractionIssue(source_ref=source, code="extraction_failed",
                message="Damage prompt scores are ambiguous; no damage conclusion extracted"))
            return result
        result.evidences.append(Evidence(
            evidence_id=make_evidence_id("image", source, "damage-hypothesis"),
            source_type="image", source_ref=source,
            claim=f"Experimental CLIP prompt ranking suggests {LABELS[best]}; human verification required.",
            confidence=float(scores[best]),
            attributes={**metadata, "damage_hypothesis": LABELS[best], "prompts": DAMAGE,
                        "scores": scores, "score_margin": margin,
                        "thresholds": {"min_score": MIN_DAMAGE_SCORE, "min_margin": MIN_MARGIN}},
        ))
    except Exception:
        # Model/library errors are observable, with details in developer logs.
        logger.exception("Vision model loading or inference failed")
        result.issues.append(ExtractionIssue(source_ref=source, code="extraction_failed",
            message="Vision model unavailable or inference output invalid; check runtime logs and local weights"))
    finally:
        prepared.image.close()
    return result
