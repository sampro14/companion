from alembic import context
from sqlalchemy import create_engine

from companion.actions import models as _actions  # noqa: F401
from companion.assistant import models as _assistant  # noqa: F401
from companion.core.config import get_settings
from companion.core.db import Base
from companion.google import models as _google  # noqa: F401
from companion.identity import models as _identity  # noqa: F401
from companion.memory import models as _memory  # noqa: F401
from companion.notifications import models as _notifications  # noqa: F401
from companion.planner import models as _planner  # noqa: F401

# Tests pass their own URL; everything else reads COMPANION_DATABASE_URL.
url = context.config.attributes.get("database_url") or get_settings().database_url

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
