# Vision Folder

The `vision/` package processes images used in insurance claims.

## What It Does

- `preprocessing.py`: normalizes, enhances, and prepares images for analysis.
- `detector.py`: detects objects, damage, or relevant regions in claim images.

The folder should return structured, traceable detection results rather than directly making claim decisions. Those results can be stored as evidence and used by the shared orchestration pipeline.
