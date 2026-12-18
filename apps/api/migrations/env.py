import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.activity import models as _activity  # noqa: F401
from app.admin import settings as _settings  # noqa: F401
from app.auth import sessions as _sessions  # noqa: F401  (registers tables for autogenerate)
from app.core.config import get_settings
from app.core.db import Base
from app.invites import models as _invites  # noqa: F401
from app.notifications import models as _notifications  # noqa: F401
from app.users import models as _users  # noqa: F401
from app.vault import models as _vault  # noqa: F401

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def do_migrations(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def main():
    engine = create_async_engine(get_settings().database_url)
    async with engine.connect() as conn:
        await conn.run_sync(do_migrations)
    await engine.dispose()


asyncio.run(main())
