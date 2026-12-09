# Database Models Folder

The `database/models/` package contains SQLAlchemy ORM models.

## What It Does

- Defines persisted tables and relationships.
- Maps application entities to database columns and constraints.
- Provides model classes used by services and database queries.

The included models cover users, policies, claims, documents, analysis results, and decision history.

Model changes must be accompanied by Alembic migration files in `backend/alembic/versions/`.
