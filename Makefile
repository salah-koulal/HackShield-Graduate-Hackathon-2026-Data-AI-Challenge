.DEFAULT_GOAL := help

PYTHON ?= python3
VENV ?= .venv
ENV_PYTHON := $(VENV)/bin/python
FORM ?= data/sample-claim/claim.json
DOCUMENT ?= data/sample-claim/repair-estimate.txt
IMAGE ?=
MODEL_CACHE ?= /tmp/vericlaim-models
export FORM DOCUMENT IMAGE MODEL_CACHE

.PHONY: help venv setup setup-vision download-model run demo form document vision test test-document test-vision check-env

help:
	@printf '%s\n' \
	  'make setup           Create .venv and install extraction/test dependencies' \
	  'make run             Run the supplied form and repair-document demos' \
	  'make form            Parse FORM=path/to/claim.json' \
	  'make document        Parse DOCUMENT=path/to/quote.pdf (TXT also supported)' \
	  'make test            Run all unit tests without downloading models' \
	  'make test-document   Run document-parser tests' \
	  'make setup-vision    Install CPU vision dependencies (larger download)' \
	  'make download-model  Download the pinned CLIP weights explicitly' \
	  'make vision IMAGE=path/to/car.jpg  Analyze a JPEG/PNG with cached weights' \
	  'make test-vision     Run vision unit tests with fake scores' \
	  '' \
	  'Overrides: VENV=veriClaimv or VENV=/tmp/vericlaim-venv' \
	  '           MODEL_CACHE=/tmp/vericlaim-models' \
	  'See RUNNING.md. No API/frontend server exists in this branch yet.'

venv:
	@test -x "$(ENV_PYTHON)" || "$(PYTHON)" -m venv "$(VENV)"

setup: venv
	"$(ENV_PYTHON)" -m pip install -r requirements-dev.txt

setup-vision: setup
	"$(ENV_PYTHON)" -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
	"$(ENV_PYTHON)" -m pip install -r backend/vision/requirements.txt

check-env:
	@test -x "$(ENV_PYTHON)" || { printf '%s\n' 'Environment missing. Run make setup or set VENV to an existing environment.'; exit 1; }

run: demo

demo: check-env
	@$(MAKE) --no-print-directory form
	@$(MAKE) --no-print-directory document

form: check-env
	@"$(ENV_PYTHON)" -c 'import json, os; from pathlib import Path; from backend.parsing.form_parser import parse_form; r = parse_form(json.loads(Path(os.environ["FORM"]).read_text(encoding="utf-8"))); print(r.model_dump_json(indent=2)); raise SystemExit(bool(r.issues))'

document: check-env
	@"$(ENV_PYTHON)" -c 'import os; from pathlib import Path; from backend.parsing.pdf_parser import parse_pdf; r = parse_pdf(Path(os.environ["DOCUMENT"])); print(r.model_dump_json(indent=2)); raise SystemExit(bool(r.issues))'

download-model: check-env
	@"$(ENV_PYTHON)" -c 'import os; from backend.vision.detector import ClipScorer; m = ClipScorer(cache_dir=os.environ["MODEL_CACHE"], allow_download=True); print("Model ready:", m.model_id, m.revision)'

vision: check-env
	@test -n "$$IMAGE" || { printf '%s\n' 'Usage: make vision IMAGE=/path/to/car.jpg'; exit 1; }
	@"$(ENV_PYTHON)" -m backend.vision "$$IMAGE" --cache-dir "$$MODEL_CACHE"

test: check-env
	"$(ENV_PYTHON)" -m pytest tests/ -q

test-document: check-env
	"$(ENV_PYTHON)" -m pytest tests/test_pdf_parser.py -v

test-vision: check-env
	"$(ENV_PYTHON)" -m pytest tests/test_vision.py -v
