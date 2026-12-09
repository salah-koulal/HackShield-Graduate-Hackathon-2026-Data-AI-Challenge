# Alembic Folder

The `alembic/` folder contains database migration configuration and migration history.

## What It Does

- `env.py`: configures Alembic for the SQLAlchemy database setup.
- `script.py.mako`: provides the template for generating migration files.
- `versions/`: contains ordered migrations that create or update database tables.

Run migrations from the `backend/` directory, for example:

```bash
uv run alembic upgrade head
uv run alembic downgrade base
```

Migration files must be committed and shared so every environment reaches the same database schema.
