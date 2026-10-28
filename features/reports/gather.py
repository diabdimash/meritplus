"""
Reading from Merit whatever a report's definition says it needs.

The definition names collections -- risers, assessments, inspections,
operations -- and this fetches those and no others. A report asking only
for the inventory makes one call a rig; one attaching assessments makes
two. Nothing is read speculatively, because a rig is a few hundred joints
and reading what nobody asked for is the difference between a report that
runs while somebody waits and one they go for coffee over.

Two tiers, which the picker shows and this enforces:

    free      the search row. One call per rig whatever the fleet size.
    costly    a detail, one call per record. Only fetched when a chosen
              column needs it, and then reported step by step, because a
              hundred joints is a hundred reads and a progress bar that
              sits still is a progress bar nobody trusts.

domain.reporting does the rest and knows nothing about any of this.
"""

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from core.logger import logger
from domain import reporting
from domain.assessment import Assessment
from domain.model import Inspection, Riser
from domain.operations import DailyReport, Operation

#: Told how far along a read is: (what, position, total). The page draws it.
Told = Optional[Callable[[str, int, int], None]]


def _risers(api, site_ids: Sequence[str]) -> List:
    out = []
    for site_id in site_ids:
        for row in api.risers_on_site(site_id):
            made = Riser.from_merit(row)
            if made is not None:
                out.append(made)
    return out


def _assessments(api, site_ids: Sequence[str]) -> List:
    return [Assessment.from_merit(row)
            for row in api.search_assessments(list(site_ids))]


def _inspections(api, site_ids: Sequence[str]) -> List:
    return [Inspection.from_merit(row)
            for row in api.inspection_rows(list(site_ids))]


def _operations(api, site_ids: Sequence[str]) -> List:
    return [Operation.from_merit(row)
            for row in api.search_operations(list(site_ids))]


#: Each collection, and the one call that reads it for a set of rigs.
SOURCES: Dict[str, Callable] = {
    'risers': _risers,
    'assessments': _assessments,
    'inspections': _inspections,
    'operations': _operations,
}

#: What a record of each kind joins on when it hangs off a riser. The
#: definition may say otherwise; this is what it means when it does not.
JOINS = {
    'assessments': 'riser_id',
    'inspections': 'riser.id',
    'daily_reports': 'operation_id',
}


def read(api, report: reporting.Report, site_ids: Sequence[str],
         told: Told = None) -> Tuple[List, Dict[str, List]]:
    """
    (the spine, the attached collection grouped by its join key).

    Handed straight to `reporting.build`. Returns empty rather than raising
    where Merit gives nothing: a report over a rig with no assessments is a
    report of a rig with no assessments, which is an answer.
    """
    if report.spine not in SOURCES:
        raise ValueError(f'nothing reads {report.spine!r}')

    if told:
        told(f'Reading {report.spine}', 0, 1)
    spine = SOURCES[report.spine](api, site_ids)
    logger.info(f'report {report.name!r}: {len(spine)} {report.spine}')

    if not report.attach:
        return spine, {}

    source = report.attach.source
    if source not in SOURCES:
        raise ValueError(f'nothing reads {source!r}')
    if told:
        told(f'Reading {source}', 0, 1)
    records = SOURCES[source](api, site_ids)
    logger.info(f'report {report.name!r}: {len(records)} {source}')

    on = report.attach.on or JOINS.get(source, 'riser_id')
    return spine, reporting.group(records, on)


def deepen(api, report: reporting.Report, rows: Sequence[reporting.Row],
           catalogue: Dict[str, reporting.Field], told: Told = None) -> None:
    """
    Fill in the fields that live on a detail, where the report wants them.

    A search row carries the decision but not the per-line anomalies, so a
    remaining-life report needs the assessment itself for every joint it
    covers. Done here, after the rows are built, so the calls are made for
    the records that survived narrowing rather than for the whole rig --
    a report of the twelve joints assessed this year costs twelve reads and
    not four hundred.

    Each attached record is read once however many rows it carries: a joint
    expanded over four lines is one call, not four.
    """
    if not reporting.costs(report, catalogue):
        return

    wanted = []
    seen = set()
    for row in rows:
        record = row.attached if report.attach else row.spine
        mark = getattr(record, 'id', None)
        if record is None or not mark or mark in seen:
            continue
        seen.add(mark)
        wanted.append(record)

    for position, record in enumerate(wanted, start=1):
        if told:
            told('Reading assessment details', position, len(wanted))
        _fill_in(api, record)


def _fill_in(api, record) -> None:
    """
    One record read whole and merged back into the one already in hand.

    Merged rather than replaced, because the search row carries fields the
    detail does not -- the riser it is about among them -- and swapping the
    object would empty columns that were already filled.
    """
    mark = getattr(record, 'id', '')
    try:
        body = api.get_assessment(mark)
    except Exception as exc:
        logger.warning(f'could not read assessment {mark}: {exc}')
        return
    if not body:
        return
    try:
        whole = Assessment.from_merit(body)
    except Exception as exc:
        logger.warning(f'could not parse assessment {mark}: {exc}')
        return

    for name, value in vars(whole).items():
        if value in (None, '', [], ()):
            continue
        if getattr(record, name, None) in (None, '', [], ()):
            setattr(record, name, value)


def estimate(report: reporting.Report, catalogue: Dict[str, reporting.Field],
             rigs: int, joints: Optional[int] = None) -> str:
    """
    What this run will ask Merit for, in words, before it is started.

    Said in reads rather than seconds. How long a read takes is Merit's
    business and varies by an order of magnitude between a quiet morning
    and a busy one, and a number of seconds that turns out to be wrong is
    worse than no number at all.
    """
    flat = rigs * (2 if report.attach else 1)
    costly = reporting.costs(report, catalogue)
    if not costly:
        return f'{flat} read{"" if flat == 1 else "s"} from Merit'
    if joints is None:
        return (f'{flat} reads, then one per record for '
                f'{", ".join(costly)} -- choose the rigs to see how many')
    return (f'{flat} reads, then up to {joints} more for '
            f'{", ".join(costly)}: {flat + joints} in all')
