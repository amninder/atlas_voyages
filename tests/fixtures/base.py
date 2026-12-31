from factory.alchemy import SQLAlchemyModelFactory

from atlas_voyages.models.core import db_session


class BaseFactory(SQLAlchemyModelFactory):
    class Meta:
        abstract = True
        sqlalchemy_session = db_session
        sqlalchemy_session_persistence = "flush"
