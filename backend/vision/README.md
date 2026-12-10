# Experimental vehicle vision — Developer 1

This module adds real pretrained CLIP inference and image preprocessing. It is a
research prototype, not a trained vehicle-damage detector or insurance appraisal.
It does not produce boxes, masks, severity, repair costs or verified damage facts.

## Setup (CPU, Python 3.11+)

From the repository root, using your virtual environment:

```sh
python -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r backend/vision/requirements.txt
python -m pip install -r requirements-dev.txt
```

The vision dependencies are separate so document/form parsing stays lightweight.
Unit tests of vision require Pillow; installing the vision requirements provides it.
Weights are approximately 600 MB and are not committed.

First run, explicitly allowing the download:

```sh
python -m backend.vision /path/to/synthetic-car.png --source-key photos/car.png --cache-dir /tmp/vericlaim-models --download-model
```

Subsequent offline runs omit `--download-model`. The default analysis function
never silently downloads. The CLI prints structured JSON, with exit code 1 when
there are issues. A clean exit does not imply a verified damage finding.

## Python interface

```python
from pathlib import Path
from backend.vision.detector import analyze_image

result = analyze_image(
    Path("uploads/demo/car.jpg"),
    source_key="photos/car.jpg",
    cache_dir="/tmp/vericlaim-models",
)
```

Validate the file path against the claim upload root before calling. Pass a stable,
unique claim-relative source key to avoid collisions across same-named files.
Developer 2 combines the result using the existing EvidenceStore builder.
Every model finding includes `requires_human_review=true`; the orchestrator must
honor this attribute. Review routing itself is not implemented here.

## Processing

1. Decode JPEG/PNG; reject extension/content mismatch, animation, files above
   10 MiB and images above 24 million pixels.
2. Apply EXIF orientation, composite transparency on white, convert to RGB.
3. Record dimensions/luminance; reject tiny (<128 px each side), nearly uniform,
   extremely dark or bright images. These are heuristic gates, not a blur detector
   or a guarantee that an image is usable.
4. Preserve the complete frame with white padding to 224x224.
5. Run pinned `openai/clip-vit-base-patch32` weights on CPU.
6. Compare fixed vehicle/document/other prompts. Abstain below 0.60 vehicle score.
7. Compare fixed dent, scratch, broken glass/light, bumper damage and no-clear-damage
   prompts. Abstain below 0.40 top score or below 0.10 margin over second place.

The thresholds are initial engineering choices, not benchmark-derived values.
CLIP is closed-set for these prompts and can be confidently wrong on out-of-domain
images. Scores are softmax-normalized similarities relative to the prompt set,
not calibrated probabilities that damage exists. Multiple damages can coexist,
but this prototype returns only the top hypothesis. "No clear damage" never proves
absence of damage. There is no side/panel localization.

Pixel measurement confidence 1.0 means deterministic measurement. Model evidence
uses its actual relative score and includes model revision, prompts, scores,
confidence semantics, and mandatory human-review metadata.

## Failures and testing

Missing/corrupt/unsupported input, failed quality checks, missing weights,
inference exceptions, malformed scores, and ambiguous results are explicit issues.
Measurements may survive model failure; inspect issues even when evidence exists.
The supplied SVG drawings are unsupported as photo input. Rasterizing a diagram
is useful only for an execution smoke test, never for damage-model accuracy.

```sh
python -m pytest tests/ -q
```

Unit tests inject explicitly fake scores, without downloading weights. Real
inference must be measured separately on a documented, permitted image set.
Do not use mock outputs or synthetic drawings to claim damage accuracy.
Models and virtual environments should stay outside Git.

## References and limitations

- [CLIP model card](https://huggingface.co/openai/clip-vit-base-patch32/blob/main/README.md)
- [Transformers CLIP interface](https://huggingface.co/docs/transformers/model_doc/clip)

The model card describes research use and requires task-specific evaluation.
This prototype has not established damage accuracy, recall or calibration. Before
a convincing photo demo, evaluate the fixed prompts on held-out permitted damage
and non-damage images, report false positives and abstentions, and replace the
adapter with a damage-trained model if these prompts are inadequate.

## Verified local execution

On 2026-12-10, 106 unit tests passed. A separate real-model offline execution on
the rasterized official synthetic diagram took 4.869 seconds including model
loading. Vehicle relevance was 0.4515, below the 0.60 threshold, so the adapter
withheld damage inference and emitted a low-quality/relevance issue.
The actual output is in `results/vision-smoke.json`. This is an execution check,
not photo accuracy evaluation; the real damage-ranking stage was not reached.
The temporary rasterized image is `/tmp/vericlaim-vision-smoke.png`.

Re-run the prepared smoke input while it exists:

```sh
OMP_NUM_THREADS=4 HF_HUB_OFFLINE=1 /tmp/vericlaim-venv/bin/python -m backend.vision /tmp/vericlaim-vision-smoke.png --cache-dir /tmp/vericlaim-models
```

An exit code of 1 is expected for this input because of abstention. For the next
evaluation, use permitted synthetic/curated vehicle photographs and measure both
damage hypotheses and abstentions. Do not lower thresholds merely to make the
diagram produce a positive result.
