from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from atlas_voyages import models as _models  # noqa: F401
from atlas_voyages.core.gateway import migrations
from atlas_voyages.core.gateway.database import dispose_database, init_database
from atlas_voyages.core.gateway.migrations import SchemaOutOfDate
from atlas_voyages.core.gateway.settings import Settings
from atlas_voyages.models.core import engines, get_metadata


class MigrationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.url = f"sqlite:///{Path(directory.name) / 'gateway.db'}"
        self.engine = sa.create_engine(self.url)
        self.addCleanup(self.engine.dispose)

    def tables(self) -> set[str]:
        return set(sa.inspect(self.engine).get_table_names()) - {"alembic_version"}


class MigrationTests(MigrationTestCase):
    def test_there_is_one_linear_history(self) -> None:
        script = ScriptDirectory.from_config(migrations.alembic_config())

        self.assertEqual(len(script.get_heads()), 1)
        self.assertEqual(migrations.head_revision(), script.get_heads()[0])
        self.assertFalse(script.get_revision(migrations.head_revision()).branch_labels)

    def test_upgrade_creates_every_model_table(self) -> None:
        migrations.upgrade(self.engine)

        self.assertEqual(self.tables(), set(get_metadata(None).tables))
        self.assertEqual(migrations.current_revision(self.engine), migrations.head_revision())

    def test_the_migrated_schema_matches_the_models(self) -> None:
        migrations.upgrade(self.engine)

        with self.engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            differences = compare_metadata(context, get_metadata(None))

        self.assertEqual(differences, [])

    def test_downgrade_removes_everything(self) -> None:
        migrations.upgrade(self.engine)
        migrations.downgrade(self.engine, "base")

        self.assertEqual(self.tables(), set())
        self.assertIsNone(migrations.current_revision(self.engine))

    def test_upgrading_twice_changes_nothing(self) -> None:
        migrations.upgrade(self.engine)
        migrations.upgrade(self.engine)

        self.assertEqual(migrations.current_revision(self.engine), migrations.head_revision())

    def test_the_partial_unique_indexes_exist(self) -> None:
        migrations.upgrade(self.engine)
        indexes = {i["name"] for t in ("psp", "ledger_entry") for i in sa.inspect(self.engine).get_indexes(t)}

        self.assertLessEqual({"uq_psp_code_active", "uq_ledger_entry_one_charge_per_attempt"}, indexes)


class StartupCheckTests(MigrationTestCase):
    def tearDown(self) -> None:
        dispose_database()

    def test_unmigrated_database_is_refused_and_not_left_open(self) -> None:
        with self.assertRaisesRegex(SchemaOutOfDate, "make migrate"):
            init_database(Settings(api_key="k", database_url=self.url))

        self.assertNotIn(None, engines)
        self.assertEqual(self.tables(), set())  # and nothing was created behind our back

    def test_a_database_behind_the_code_is_refused(self) -> None:
        migrations.upgrade(self.engine)

        with self.engine.begin() as connection:
            connection.execute(sa.text("update alembic_version set version_num = '0000'"))

        with self.assertRaises(SchemaOutOfDate):
            init_database(Settings(api_key="k", database_url=self.url))

    def test_a_migrated_database_starts(self) -> None:
        migrations.upgrade(self.engine)

        init_database(Settings(api_key="k", database_url=self.url))

        with engines[None].connect() as connection:
            self.assertEqual(connection.execute(sa.text("select count(*) from payment")).scalar(), 0)

    def test_in_memory_databases_are_created_directly(self) -> None:
        init_database(Settings(api_key="k"))

        self.assertIn("payment", sa.inspect(engines[None]).get_table_names())
