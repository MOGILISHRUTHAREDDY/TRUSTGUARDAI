from alembic import context
from sqlalchemy import create_engine, pool

from backend.config import Settings
from backend.history import Base

url = Settings().database_url
if not url:
    raise RuntimeError("Set TRUTHLENS_DATABASE_URL before running Alembic.")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
