"""
Gathering from Merit what the fill rules need.

The rules in fill.py take a `JointFacts` and know nothing about Merit. This is
the other half: turning a site into a `JointFacts` per joint. Keeping the two
apart is what lets the rules be checked against a real completed workbook
without a login.

Three calls, not three per row. The roster and the inspections come back whole
and are matched locally, because a sheet of a hundred joints searched one at a
time is a hundred round trips to answer a question one round trip already
answered. Only the per riser lookup is unavoidable, because buoyancy and water
depth are on the riser record and not in the search result.

Runs on a worker thread. Everything it needs is passed in, and it never reaches
for a session or a page.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, List, Optional

from core.api_client import MeritAPIClient
from core.logger import logger
from features.cos import naming
from features.cos.fill import JointFacts


@dataclass
class Roster:
    """
    Every joint on a site, findable by either of the two things a sheet holds.

    Serial numbers are indexed with their punctuation removed, because a sheet
    that came from a certificate number has lost the dashes Merit keeps.
    """
    by_serial: Dict[str, JointFacts]
    by_joint: Dict[str, JointFacts]

    def find(self, serial='', joint='') -> Optional[JointFacts]:
        if serial:
            found = self.by_serial.get(naming.strip_dashes(serial).casefold())
            if found:
                return found
        if joint:
            return self.by_joint.get(naming.strip_dashes(joint).casefold())
        return None

    def __len__(self) -> int:
        return len(self.by_serial)


def gather(auth, site_id: str, wanted: Optional[List[JointFacts]] = None,
           progress: Optional[Callable[[int, int, str], None]] = None) -> Roster:
    """
    Build the roster for one site.

    `progress` is called as (done, total, message) while the per riser lookups
    run, which is the slow part and the only part worth showing.
    """
    api = MeritAPIClient(auth)

    risers = api.search_risers([site_id])
    if not risers:
        logger.warning(f"No risers on site {site_id}")
        return Roster({}, {})

    last_seen = _last_inspection_per_riser(api, site_id)

    by_serial: Dict[str, JointFacts] = {}
    by_joint: Dict[str, JointFacts] = {}
    total = len(risers)

    for index, riser in enumerate(risers, start=1):
        riser_id = riser.get('id')
        serial = str(riser.get('serialNumber') or riser.get('serialnumber') or '').strip()
        joint = str(riser.get('jointNumber') or '').strip()

        if progress:
            progress(index, total, f'Reading joint {joint or serial}')

        facts = JointFacts(
            serial=serial,
            joint_number=joint,
            riser_id=riser_id or '',
            last_inspection=last_seen.get(riser_id),
        )

        detail = api.get_riser_info(riser_id) if riser_id else None
        if detail:
            facts.has_buoyancy = detail.get('buoyancy') == 1
            facts.water_depth = detail.get('waterDepth')

        if serial:
            by_serial[naming.strip_dashes(serial).casefold()] = facts
        if joint:
            by_joint[naming.strip_dashes(joint).casefold()] = facts

    logger.info(f"Roster for site {site_id}: {len(by_serial)} joints, "
                f"{sum(1 for f in by_serial.values() if f.last_inspection)} inspected")
    return Roster(by_serial, by_joint)


def _last_inspection_per_riser(api: MeritAPIClient, site_id: str) -> Dict[str, datetime]:
    """
    The most recent inspection date for each riser, in any state.

    Any state on purpose: a certificate records when the joint was last looked
    at, which is true whether or not the paperwork has been confirmed since.
    """
    found = api.search_inspections([site_id])
    inspections = (found or {}).get('data', {}).get('inspections', [])

    latest: Dict[str, datetime] = {}
    for inspection in inspections:
        riser_id = (inspection.get('riser') or {}).get('id')
        when = _moment(inspection)
        if not riser_id or not when:
            continue
        if riser_id not in latest or when > latest[riser_id]:
            latest[riser_id] = when

    logger.info(f"{len(latest)} risers have an inspection on site {site_id}")
    return latest


def _moment(inspection: Dict) -> Optional[datetime]:
    """Merit sends epoch seconds on some endpoints and milliseconds on others."""
    for key in ('dateCreated', 'date', 'createdAt', 'inspectionDate'):
        raw = inspection.get(key)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
            try:
                return datetime.fromtimestamp(raw / 1000 if raw > 1e10 else raw)
            except (ValueError, OSError, OverflowError):
                continue
    return None
