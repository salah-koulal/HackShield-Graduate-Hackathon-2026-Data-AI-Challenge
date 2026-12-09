# Database Folder

The `database/` package manages SQLAlchemy database models and database connections.

## What It Does

- Creates database engines and sessions in `connection.py`.
- Defines SQLAlchemy's shared declarative base in `base.py`.
- Defines the application's database tables in `models/`.
- Seeds optional demo data in `seed.py`.

## Models

The database models represent users, policies, claims, documents, analysis results, and claim decision history.

Database schema changes should be implemented as Alembic migrations rather than by manually editing the database.
