from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings
from app.core.database import Base
from app.modules.admin import models as admin_models  # noqa: F401 - registers tables
from app.modules.clubs import models as clubs_models  # noqa: F401
from app.modules.draws import models as draws_models  # noqa: F401
from app.modules.players import models as players_models  # noqa: F401
from app.modules.products import models as products_models  # noqa: F401
from app.modules.regions import models as regions_models  # noqa: F401
from app.modules.sources import models as sources_models  # noqa: F401
from app.modules.tournaments import models as tournaments_models  # noqa: F401

target_metadata = Base.metadata
database_url = str(get_settings().database_url)

if context.is_offline_mode():
    context.configure(url=database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(database_url, poolclass=pool.NullPool).connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
