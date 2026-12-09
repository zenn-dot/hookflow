from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parent.parent


def test_migrations_upgrade_and_downgrade(tmp_path):
    """Runs the real Alembic migration on a throwaway SQLite file."""
    db_url = f"sqlite:///{tmp_path / 'migration_test.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(config, "head")
    tables = set(inspect(create_engine(db_url)).get_table_names())
    assert {"webhooks", "events", "deliveries", "delivery_attempts"} <= tables

    command.downgrade(config, "base")
    tables = set(inspect(create_engine(db_url)).get_table_names())
    assert "webhooks" not in tables
