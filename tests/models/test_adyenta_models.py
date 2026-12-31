"""Delete rules of the Adyenta sandbox tables."""

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.constants.adyenta import ADYENTA_BIND_KEY
from atlas_voyages.models.adyenta import AdyentaToken, AdyentaTransaction
from atlas_voyages.models.core import bind_keys, db_session, engines, get_metadata

from ..core.adyenta.support import AdyentaTestCase


class AdyentaDeleteRuleTests(AdyentaTestCase):
    """RESTRICT protects charged tokens and CASCADE removes refunds with their charge."""

    def setUp(self) -> None:
        """Enforce foreign keys and make a token, a charge and a refund."""
        super().setUp()
        with engines[ADYENTA_BIND_KEY].connect() as connection:  # one shared connection
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")

        self.token_id = self.token()
        self.charge_ref = self.charge(self.token_id)["pspReference"]
        self.refund_ref = self.refund(self.charge_ref, "1.00")["pspReference"]

    def delete(self, model, pk_value: str) -> None:
        """Delete one row with SQL so only the database rule acts."""
        pk = next(iter(model.__table__.primary_key.columns))
        db_session.execute(sa.delete(model).where(pk == pk_value))
        db_session.commit()
        db_session.remove()

    def count(self, model) -> int:
        """Count rows of a model."""
        try:
            return db_session.scalar(sa.select(sa.func.count()).select_from(model))
        finally:
            db_session.remove()

    def test_tables_are_on_their_own_metadata(self) -> None:
        """The sandbox tables are not on the default metadata."""
        self.assertIn(ADYENTA_BIND_KEY, bind_keys())
        self.assertIn("adyenta_transaction", get_metadata(ADYENTA_BIND_KEY).tables)
        self.assertNotIn("adyenta_transaction", get_metadata(None).tables)

    def test_charged_token_cannot_be_deleted(self) -> None:
        """RESTRICT: deleting a token that has a charge fails."""
        with self.assertRaises(sa_exc.IntegrityError):
            self.delete(AdyentaToken, self.token_id)

    def test_deleting_a_charge_removes_its_refunds(self) -> None:
        """CASCADE: the refund goes with its charge."""
        self.delete(AdyentaTransaction, self.charge_ref)

        self.assertEqual(self.count(AdyentaTransaction), 0)

    def test_every_foreign_key_has_an_explicit_rule(self) -> None:
        """No sandbox foreign key uses the database default."""
        for table in get_metadata(ADYENTA_BIND_KEY).tables.values():
            for fk in table.foreign_keys:
                with self.subTest(table=table.name, column=fk.parent.name):
                    self.assertIn(fk.ondelete, {"CASCADE", "SET NULL", "RESTRICT"})
