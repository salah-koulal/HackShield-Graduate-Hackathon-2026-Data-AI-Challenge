# Tests Folder

The `tests/` folder contains automated pytest tests for the backend.

## What It Does

- `conftest.py`: provides shared fixtures and test setup.
- `test_claims.py`: tests claim API endpoints and claim workflows.
- `test_files.py`: tests file upload and document storage behavior.

Run the test suite from `backend/`:

```bash
uv run pytest
```

Tests should verify HTTP behavior, validation, database changes, file handling, and integration between modules.
