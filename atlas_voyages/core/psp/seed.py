"""Make sure the known PSPs exist, with their currencies and regions."""

from __future__ import annotations

import dataclasses

import sqlalchemy as sa
from sqlalchemy.orm import Session

from atlas_voyages.models import Psp, PspCurrency, PspRegion
from atlas_voyages.models.enums import Region


@dataclasses.dataclass(frozen=True)
class PspSeed:
    """What we know about a vendor from its contract.

    Attributes:
        code (str): Matches the integration client's ``code``.
        name (str): Display name.
        priority (int): Lower is tried first.
        currencies (tuple[str, ...]): ISO codes the vendor accepts, uppercase.
        regions (tuple[Region, ...]): Regions we route to this vendor.
    """

    code: str
    name: str
    priority: int
    currencies: tuple[str, ...]
    regions: tuple[Region, ...]


KNOWN_PSPS = (
    PspSeed("stripely", "Stripely", 10, ("USD", "GBP"), (Region.US, Region.EU)),
    PspSeed("adyenta", "Adyenta", 20, ("USD", "EUR"), (Region.US, Region.EU)),
)
"""The two vendors of the MVP. East Asia has no vendor yet."""


def seed_psps(session: Session, known: tuple[PspSeed, ...] = KNOWN_PSPS) -> list[str]:
    """Create the PSPs, currencies and regions that are missing. Existing rows stay as they are.

    Safe to run on every start: a PSP that exists keeps its priority and its enabled
    flag, so an operator's changes survive, and only missing currencies and regions
    are added.

    Args:
        session (Session): The session of the transaction that does the seeding.
        known (tuple[PspSeed, ...]): The vendors to ensure.

    Returns:
        list[str]: The codes of the PSPs that were created.

    Example:
        >>> from atlas_voyages.core.psp.seed import seed_psps
        >>> from atlas_voyages.core.uow import unit_of_work
        >>> with unit_of_work() as session:
        ...     seed_psps(session)
        []
    """
    created = []

    for seed in known:
        psp = session.scalar(sa.select(Psp).where(Psp.code == seed.code))

        if psp is None:
            psp = Psp(code=seed.code, name=seed.name, priority=seed.priority)
            session.add(psp)
            session.flush()
            created.append(seed.code)

        have_currencies = set(session.scalars(sa.select(PspCurrency.currency).where(PspCurrency.psp_id == psp.id)))
        have_regions = set(session.scalars(sa.select(PspRegion.region).where(PspRegion.psp_id == psp.id)))
        session.add_all(
            PspCurrency(psp_id=psp.id, currency=c) for c in seed.currencies if c not in have_currencies
        )
        session.add_all(PspRegion(psp_id=psp.id, region=r) for r in seed.regions if r not in have_regions)

    session.flush()
    return created
