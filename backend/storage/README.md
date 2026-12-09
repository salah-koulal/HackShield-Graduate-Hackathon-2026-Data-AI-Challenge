# Storage Folder

The `storage/` package will contain file-storage implementations for uploaded claim documents.

## What It Does

- Defines how files are saved, retrieved, listed, and deleted.
- Separates storage behavior from API routes and business logic.
- Keeps local and future remote storage implementations behind a common interface.

The existing `file_manager.py` should implement file-name safety, upload directory management, duplicate or overwrite rules, and document cleanup.
