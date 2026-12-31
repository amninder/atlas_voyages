"""Delete rules of the Stripely sandbox tables."""

import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from atlas_voyages.constants.stripely import STRIPELY_BIND_KEY
from atlas_voyages.core.stripely.refunds import create_refund
from atlas_voyages.models.core import bind_keys, db_session, engines, get_metadata
from atlas_voyages.models.stripely import (
    StripelyCharge,
    StripelyIdempotencyKey,
    StripelyRefund,
    StripelyToken,
)

from ..core.stripely.support import StripelyTestCase


class StripelyDeleteRuleTests(StripelyTestCase):
    """RESTRICT protects charged tokens, CASCADE removes refunds, SET NULL keeps answers."""

    def setUp(self) -> None:
        """Enforce foreign keys and make a token, a charge, a refund and a key."""
        super().setUp()
        with engines[STRIPELY_BIND_KEY].connect() as connection:  # one shared connection
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        self.token_id = self.token()
        self.charge_id = self.charge(self.token_id, idempotency_key="k").body["id"]
        create_refund(self.ctx, charge_id=self.charge_id, amount=100)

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
        self.assertIn(STRIPELY_BIND_KEY, bind_keys())
        self.assertIn("stripely_charge", get_metadata(STRIPELY_BIND_KEY).tables)
        self.assertNotIn("stripely_charge", get_metadata(None).tables)

    def test_charged_token_cannot_be_deleted(self) -> None:
        """RESTRICT: deleting a token that has a charge fails."""
        with self.assertRaises(sa_exc.IntegrityError):
            self.delete(StripelyToken, self.token_id)

    def test_deleting_charge_cascades_refunds_and_nulls_the_key(self) -> None:
        """The refund goes, the stored idempotency answer stays with no charge."""
        self.delete(StripelyCharge, self.charge_id)

        self.assertEqual(self.count(StripelyRefund), 0)
        row = db_session.get(StripelyIdempotencyKey, "k")
        self.assertIsNone(row.charge_id)
        db_session.remove()

    def test_every_foreign_key_has_an_explicit_rule(self) -> None:
        """No sandbox foreign key uses the database default."""
        for table in get_metadata(STRIPELY_BIND_KEY).tables.values():
            for fk in table.foreign_keys:
                with self.subTest(table=table.name, column=fk.parent.name):
                    self.assertIn(fk.ondelete, {"CASCADE", "SET NULL", "RESTRICT"})
