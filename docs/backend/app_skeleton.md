# FastAPI App Skeleton

The backend starts from `backend.main:create_app`, which constructs the FastAPI
application and mounts route modules.

## Layers

- `backend/api`: HTTP route modules and FastAPI dependency wiring.
- `backend/services`: application workflows and business decisions.
- `backend/repositories`: database access behind small repository classes.
- `backend/db`: SQLAlchemy base metadata, engine, session factory, and DB
  session dependency.
- `backend/schemas`: Pydantic request and response models.

## Database Dependency

Routes receive database access through `get_db_session`. The dependency yields a
SQLAlchemy `Session` from the configured session factory and closes it after the
request.

The database URL comes from `backend.config.Settings.database_url`. Plain
`postgresql://` URLs are normalized to `postgresql+psycopg://` before creating
the SQLAlchemy engine.

## Health Route

`GET /health` and `GET /api/health` both execute a lightweight `SELECT 1`
through the repository/service path. A healthy database returns:

```json
{
  "status": "ok",
  "checks": {
    "database": "ok"
  }
}
```

Future route groups should follow the same structure: route module, service,
repository, and schemas as needed.

