"""Run: python -m backend.vision IMAGE --cache-dir /tmp/vericlaim-models."""
import argparse
from pathlib import Path

from backend.vision.detector import analyze_image

def main():
    parser = argparse.ArgumentParser(description="Experimental vehicle-image extraction")
    parser.add_argument("image", type=Path)
    parser.add_argument("--source-key")
    parser.add_argument("--cache-dir", default="/tmp/vericlaim-models")
    parser.add_argument("--download-model", action="store_true",
                        help="Explicitly permit pretrained model download (~600 MB)")
    args = parser.parse_args()
    result = analyze_image(args.image, source_key=args.source_key,
                           cache_dir=args.cache_dir, allow_download=args.download_model)
    print(result.model_dump_json(indent=2))
    return 1 if result.issues else 0

if __name__ == "__main__":
    raise SystemExit(main())
