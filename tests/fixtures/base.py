"""Base class for the factory_boy fixtures. Every factory saves through ``db_session``."""

from factory.alchemy import SQLAlchemyModelFactory

from atlas_voyages.models.core import db_session


class BaseFactory(SQLAlchemyModelFactory):
    """Parent of every fixture factory.

    Objects are flushed, not committed, so they get their ids and can be queried in the
    same session. Call ``db_session.commit()`` in a test to make them permanent.
    """

    class Meta:
        """Factory options shared by every fixture."""

        abstract = True
        sqlalchemy_session = db_session
        sqlalchemy_session_persistence = "flush"
