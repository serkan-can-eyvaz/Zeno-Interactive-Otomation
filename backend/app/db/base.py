"""Declarative base for SQLAlchemy models.

Future models (e.g. dynamically registered Zeno Nodes) should inherit from
``Base`` and be imported here so Alembic can discover their metadata.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""
