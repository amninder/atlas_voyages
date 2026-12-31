"""Tests for the ``Model`` declarative base in ``atlas_voyages.models.core``.

Throwaway models are defined inside the tests. ``Model`` shares one ``MetaData`` per
bind key, so every model class here has a unique name.
"""

import threading
import unittest
from typing import Any, ClassVar

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc
import sqlalchemy.orm as sa_orm
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.pool import StaticPool

from atlas_voyages.models.core import (
    Model,
    Session,
    bind_keys,
    configure_engines,
    db_session,
    engines,
    get_metadata,
)
from atlas_voyages.models.core.model import camel_to_snake_case

SQLITE_OPTIONS = {
    "poolclass": StaticPool,
    "connect_args": {"check_same_thread": False},
}


class CamelToSnakeCaseTests(unittest.TestCase):
    def test_conversions(self) -> None:
        cases = {
            "CamelCase": "camel_case",
            "HTTPServer": "http_server",
            "User2FA": "user2_fa",
            "_Private": "private",
        }

        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(camel_to_snake_case(name), expected)


class TableNameTests(unittest.TestCase):
    def test_generated_name(self) -> None:
        class TnGeneratedCustomer(Model):
            id: Mapped[int] = mapped_column(primary_key=True)

        self.assertEqual(TnGeneratedCustomer.__tablename__, "tn_generated_customer")

    def test_explicit_name_is_kept(self) -> None:
        class TnExplicit(Model):
            __tablename__ = "tn_explicit_custom"
            id: Mapped[int] = mapped_column(primary_key=True)

        self.assertEqual(TnExplicit.__tablename__, "tn_explicit_custom")

    def test_abstract_has_no_table_and_subclass_does(self) -> None:
        class TnAbstract(Model):
            __abstract__ = True

        class TnConcrete(TnAbstract):
            id: Mapped[int] = mapped_column(primary_key=True)

        self.assertFalse(hasattr(TnAbstract, "__table__"))
        self.assertEqual(TnConcrete.__tablename__, "tn_concrete")

    def test_declared_attr_is_respected(self) -> None:
        class TnDeclared(Model):
            @sa_orm.declared_attr.directive
            def __tablename__(cls) -> str:
                return "tn_declared_special"

            id: Mapped[int] = mapped_column(primary_key=True)

        self.assertEqual(TnDeclared.__table__.name, "tn_declared_special")

    def test_model_itself_has_no_table(self) -> None:
        self.assertFalse(hasattr(Model, "__table__"))


class InheritanceTests(unittest.TestCase):
    def test_joined_table_inheritance(self) -> None:
        class JtParty(Model):
            id: Mapped[int] = mapped_column(primary_key=True)
            kind: Mapped[str]
            __mapper_args__: ClassVar[dict[str, Any]] = {"polymorphic_on": "kind", "polymorphic_identity": "p"}

        class JtGuest(JtParty):
            id: Mapped[int] = mapped_column(sa.ForeignKey("jt_party.id"), primary_key=True)
            __mapper_args__: ClassVar[dict[str, Any]] = {"polymorphic_identity": "g"}

        self.assertEqual(JtGuest.__table__.name, "jt_guest")
        self.assertIsNot(JtGuest.__table__, JtParty.__table__)

    def test_single_table_inheritance(self) -> None:
        class StEmployee(Model):
            id: Mapped[int] = mapped_column(primary_key=True)
            type: Mapped[str]
            __mapper_args__: ClassVar[dict[str, Any]] = {"polymorphic_on": "type", "polymorphic_identity": "e"}

        class StManager(StEmployee):
            __mapper_args__: ClassVar[dict[str, Any]] = {"polymorphic_identity": "m"}

        self.assertIs(StManager.__table__, StEmployee.__table__)
        self.assertNotIn("__tablename__", StManager.__dict__)


class BindKeyTests(unittest.TestCase):
    def test_bind_key_selects_metadata(self) -> None:
        class BkDefault(Model):
            id: Mapped[int] = mapped_column(primary_key=True)

        class BkAudit(Model):
            __bind_key__ = "audit"
            id: Mapped[int] = mapped_column(primary_key=True)

        class BkAuditChild(BkAudit):
            id: Mapped[int] = mapped_column(sa.ForeignKey("bk_audit.id"), primary_key=True)

        self.assertIs(BkDefault.metadata, Model.metadata)
        self.assertIn("bk_default", Model.metadata.tables)
        self.assertIs(BkAudit.metadata, get_metadata("audit"))
        self.assertIn("bk_audit", get_metadata("audit").tables)
        self.assertNotIn("bk_audit", Model.metadata.tables)
        self.assertIs(BkAuditChild.metadata, get_metadata("audit"))

    def test_explicit_metadata_ignores_bind_key(self) -> None:
        own = sa.MetaData()

        class BkOwn(Model):
            __bind_key__ = "audit"
            metadata = own
            id: Mapped[int] = mapped_column(primary_key=True)

        self.assertIs(BkOwn.metadata, own)
        self.assertNotIn("bk_own", get_metadata("audit").tables)

    def test_bind_keys_order(self) -> None:
        get_metadata("zeta")
        get_metadata("alpha")

        keys = bind_keys()

        self.assertIsNone(keys[0])
        self.assertEqual(keys[1:], sorted(k for k in keys[1:] if k is not None))


class NamingConventionTests(unittest.TestCase):
    def test_unique_constraint_name(self) -> None:
        class NcCustomer(Model):
            id: Mapped[int] = mapped_column(primary_key=True)
            email: Mapped[str] = mapped_column(unique=True)

        names = {c.name for c in NcCustomer.__table__.constraints}

        self.assertIn("uq_nc_customer_email", names)
        self.assertIn("pk_nc_customer", names)


class DbTestCase(unittest.TestCase):
    """Sets up in-memory engines for the default and ``audit`` binds."""

    def setUp(self) -> None:
        configure_engines({None: "sqlite://", "audit": "sqlite://"}, **SQLITE_OPTIONS)
        db_session.remove()

    def tearDown(self) -> None:
        db_session.remove()
        configure_engines({})


class ReprTests(DbTestCase):
    def test_repr_lifecycle(self) -> None:
        class RpCustomer(Model):
            id: Mapped[int] = mapped_column(primary_key=True)

        Model.metadata.create_all(engines[None], tables=[RpCustomer.__table__])
        obj = RpCustomer()

        self.assertEqual(repr(obj), f"<RpCustomer (transient {id(obj)})>")

        db_session.add(obj)
        self.assertEqual(repr(obj), f"<RpCustomer (pending {id(obj)})>")

        db_session.flush()
        self.assertEqual(repr(obj), f"<RpCustomer {obj.id}>")

    def test_composite_key_repr(self) -> None:
        class RpLink(Model):
            a: Mapped[int] = mapped_column(primary_key=True)
            b: Mapped[int] = mapped_column(primary_key=True)

        Model.metadata.create_all(engines[None], tables=[RpLink.__table__])
        obj = RpLink(a=1, b=2)
        db_session.add(obj)
        db_session.flush()

        self.assertEqual(repr(obj), "<RpLink 1, 2>")


class SessionBindTests(DbTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        class SbDefault(Model):
            id: Mapped[int] = mapped_column(primary_key=True)

        class SbAudit(Model):
            __bind_key__ = "audit"
            id: Mapped[int] = mapped_column(primary_key=True)

        class SbAuditChild(SbAudit):
            id: Mapped[int] = mapped_column(sa.ForeignKey("sb_audit.id"), primary_key=True)

        cls.default, cls.audit, cls.child = SbDefault, SbAudit, SbAuditChild

    def test_routes_by_bind_key(self) -> None:
        self.assertIs(db_session.get_bind(mapper=self.default), engines[None])
        self.assertIs(db_session.get_bind(mapper=self.audit), engines["audit"])
        self.assertIs(db_session.get_bind(mapper=self.child), engines["audit"])

    def test_routes_by_clause(self) -> None:
        self.assertIs(db_session.get_bind(clause=self.audit.__table__), engines["audit"])

    def test_explicit_bind_wins(self) -> None:
        other = sa.create_engine("sqlite://")

        self.assertIs(db_session.get_bind(mapper=self.audit, bind=other), other)

    def test_missing_engine_raises(self) -> None:
        del engines["audit"]

        with self.assertRaises(sa_exc.UnboundExecutionError):
            db_session.get_bind(mapper=self.audit)

    def test_queries_hit_the_right_database(self) -> None:
        Model.metadata.create_all(engines[None], tables=[self.default.__table__])
        get_metadata("audit").create_all(
            engines["audit"], tables=[self.audit.__table__, self.child.__table__]
        )

        db_session.add_all([self.default(id=1), self.audit(id=7)])
        db_session.commit()

        self.assertEqual(db_session.scalars(sa.select(self.default.id)).all(), [1])
        self.assertEqual(db_session.scalars(sa.select(self.audit.id)).all(), [7])

    def test_session_class(self) -> None:
        self.assertIsInstance(db_session(), Session)


class ScopedSessionTests(DbTestCase):
    def test_same_session_in_one_thread(self) -> None:
        self.assertIs(db_session(), db_session())

    def test_different_session_per_thread(self) -> None:
        sessions: list[Session] = []

        def work() -> None:
            sessions.append(db_session())
            db_session.remove()

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()

        self.assertIsNot(sessions[0], db_session())

    def test_pending_objects_are_not_shared(self) -> None:
        class ScItem(Model):
            id: Mapped[int] = mapped_column(primary_key=True)

        Model.metadata.create_all(engines[None], tables=[ScItem.__table__])
        db_session.add(ScItem(id=1))
        seen: list[int] = []

        def work() -> None:
            seen.append(len(db_session.new))
            db_session.remove()

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()

        self.assertEqual(seen, [0])
        self.assertEqual(len(db_session.new), 1)

    def test_remove_gives_new_session(self) -> None:
        first = db_session()
        db_session.remove()

        self.assertIsNot(first, db_session())


class ConfigureEnginesTests(unittest.TestCase):
    def tearDown(self) -> None:
        configure_engines({})

    def test_default_is_one_in_memory_sqlite_engine(self) -> None:
        """With no argument there is a single default engine on in-memory SQLite."""
        configure_engines()

        self.assertEqual(list(engines), [None])
        self.assertEqual(str(engines[None].url), "sqlite://")

    def test_default_database_is_shared_between_threads(self) -> None:
        """A table made in one thread is visible in another thread."""
        configure_engines()
        with engines[None].begin() as connection:
            connection.exec_driver_sql("CREATE TABLE shared (id INTEGER)")
        seen: list[int] = []

        def work() -> None:
            with engines[None].connect() as connection:
                seen.append(connection.exec_driver_sql("SELECT count(*) FROM shared").scalar())

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()

        self.assertEqual(seen, [0])

    def test_default_options_can_be_overridden(self) -> None:
        """Options passed by the caller win over the in-memory defaults."""
        configure_engines(poolclass=sa.pool.NullPool)

        self.assertIsInstance(engines[None].pool, sa.pool.NullPool)

    def test_empty_mapping_clears_the_engines(self) -> None:
        """``{}`` is not the same as ``None``: it creates nothing."""
        configure_engines()
        configure_engines({})

        self.assertEqual(engines, {})

    def test_explicit_urls_are_used_as_given(self) -> None:
        """Explicit URLs do not get the in-memory defaults."""
        configure_engines({None: "sqlite://", "audit": "sqlite://"})

        self.assertEqual(set(engines), {None, "audit"})
        self.assertNotIsInstance(engines[None].pool, StaticPool)

    def test_second_call_replaces_and_disposes(self) -> None:
        configure_engines({None: "sqlite://"})
        old = engines[None]
        disposed: list[bool] = []
        old.dispose = lambda *a, **k: disposed.append(True)  # type: ignore[method-assign]

        configure_engines({None: "sqlite://"})

        self.assertTrue(disposed)
        self.assertIsNot(engines[None], old)


if __name__ == "__main__":
    unittest.main()
