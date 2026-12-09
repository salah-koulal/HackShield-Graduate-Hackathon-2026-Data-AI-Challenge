# API Services Folder

The `api/services/` package contains backend business logic used by API routes.

## What It Does

- `claim_service.py`: manages claim creation, status updates, and assessment retrieval.
- `file_service.py`: validates uploaded files and stores or organizes their data.

Services keep database queries and domain operations out of route modules. API routes should call services and convert their results into HTTP responses.
