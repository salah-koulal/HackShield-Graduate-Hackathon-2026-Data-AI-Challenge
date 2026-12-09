# Fraud Folder

The `fraud/` package evaluates potential fraud indicators and produces a fraud score.

## What It Does

- `rules.py`: applies explicit fraud-detection rules.
- `consistency.py`: compares claim fields and evidence for contradictions or inconsistencies.
- `scorer.py`: combines rule and consistency results into a score.

This package should provide evidence and confidence for review. It should not make the final claim decision; the shared decision engine owns the final policy decision and routing.
