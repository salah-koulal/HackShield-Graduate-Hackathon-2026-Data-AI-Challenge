# API Folder

The `api/` package contains the HTTP-facing FastAPI layer.

## What It Does

- Defines claim endpoints in `claims.py`.
- Defines request and response validation models in `schemas.py`.
- Provides shared dependencies, such as database sessions, in `dependencies.py`.
- Keeps request handling separate from database and processing logic.

## Subfolders

- `services/`: application logic for claims and uploaded files.

API routes should receive requests, validate input, call the appropriate service or module, and return consistent HTTP responses.
