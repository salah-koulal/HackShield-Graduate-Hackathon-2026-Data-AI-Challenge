# Parsing Folder

The `parsing/` package handles extraction of information from uploaded claim documents.

## What It Does

- `validator.py`: validates documents and extracted content.
- `form_parser.py`: extracts fields from claim forms.
- `pdf_parser.py`: extracts text and structure from PDF documents.
- `ocr.py`: reads text from images or scanned documents.

This folder belongs to the document parsing and AI extraction pipeline. Its output should provide structured evidence for the shared core/orchestrator modules.
