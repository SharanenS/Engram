import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text


def configuration():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


def test_one_head_and_postgres_offline_sql():
    config = configuration()
    assert ScriptDirectory.from_config(config).get_heads() == ["0011_github_integration"]
    output = io.StringIO()
    config.output_buffer = output
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "0001_foundation" in sql
    assert "CREATE TABLE alembic_version" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "public.engram_workspace" in sql
    assert "'{\"skip\":true}'" in sql


def test_local_upgrade_downgrade_and_repeat():
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            config = configuration()
            config.attributes["connection"] = connection
            command.upgrade(config, "0001_foundation")
            command.upgrade(config, "0001_foundation")
            assert (
                connection.execute(text("select version_num from alembic_version")).scalar_one()
                == "0001_foundation"
            )
            assert inspect(connection).get_table_names() == ["alembic_version"]
            command.downgrade(config, "base")
            assert (
                connection.execute(text("select count(*) from alembic_version")).scalar_one() == 0
            )
    finally:
        engine.dispose()
