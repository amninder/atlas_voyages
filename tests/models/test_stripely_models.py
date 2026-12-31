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
    def setUp(self) -> None:
        super().setUp()
        with engines[STRIPELY_BIND_KEY].connect() as connection:  # one shared connection
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        self.token_id = self.token()
        self.charge_id = self.charge(self.token_id, idempotency_key="k").body["id"]
        create_refund(self.ctx, charge_id=self.charge_id, amount=100)

    def delete(self, model, pk_value: str) -> None:
        pk = next(iter(model.__table__.primary_key.columns))
        db_session.execute(sa.delete(model).where(pk == pk_value))
        db_session.commit()
        db_session.remove()

    def count(self, model) -> int:
        try:
            return db_session.scalar(sa.select(sa.func.count()).select_from(model))
        finally:
            db_session.remove()

    def test_tables_are_on_their_own_metadata(self) -> None:
        self.assertIn(STRIPELY_BIND_KEY, bind_keys())
        self.assertIn("stripely_charge", get_metadata(STRIPELY_BIND_KEY).tables)
        self.assertNotIn("stripely_charge", get_metadata(None).tables)

    def test_charged_token_cannot_be_deleted(self) -> None:
        with self.assertRaises(sa_exc.IntegrityError):
            self.delete(StripelyToken, self.token_id)

    def test_deleting_charge_cascades_refunds_and_nulls_the_key(self) -> None:
        self.delete(StripelyCharge, self.charge_id)

        self.assertEqual(self.count(StripelyRefund), 0)
        row = db_session.get(StripelyIdempotencyKey, "k")
        self.assertIsNone(row.charge_id)
        db_session.remove()

    def test_every_foreign_key_has_an_explicit_rule(self) -> None:
        for table in get_metadata(STRIPELY_BIND_KEY).tables.values():
            for fk in table.foreign_keys:
                with self.subTest(table=table.name, column=fk.parent.name):
                    self.assertIn(fk.ondelete, {"CASCADE", "SET NULL", "RESTRICT"})
