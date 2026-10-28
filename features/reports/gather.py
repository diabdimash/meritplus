"""
Reading from Merit whatever a report's definition says it needs.

The definition names collections -- risers, assessments, inspections,
operations -- and this fetches those and no others. A report asking only
for the inventory makes one call a rig; one attaching assessments makes
two. Nothing is read speculatively, because a rig is a few hundred joints
and reading what nobody asked for is the difference between a report that
runs while somebody waits and one they go for coffee over.

Two tiers, which the builder shows and this enforces:

    free      the search row. One call per rig whatever the fleet size.
    detail    one call per record. Only made when the report needs it --
              a costly column, or a split over the lines or welds, which
              are on the detail and nowhere else -- and then reported step
              by step, because a hundred joints is a hundred reads and a
              progress bar that sits still is a progress bar nobody trusts.

The order is the point. Rows are picked from the search rows; the records
that survived are read whole; only then are rows split over their lines.
The first version split first, over a list a search row does not carry, and
every joint came out one row with no remaining life on it.

domain.reporting does the shaping and knows nothing about any of this.
"""

import dataclasses
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from core.logger import logger
from domain import reporting
from domain.assessment import Assessment
from domain.model import Inspection, Riser
from domain.operations import Operation

#: Told how far along a read is: (what, position, total). The page draws it.
Told = Optional[Callable[[str, int, int], None]]

#: Asked between reads whether to give up. The run checks rather than being
#: killed, so it stops between two calls and never halfway through one.
Stop = Optional[Callable[[], bool]]


class Stopped(Exception):
    """Somebody cancelled the run. Not a failure, and not reported as one."""


def _check(stop: Stop):
    if stop and stop():
        raise Stopped()


def _risers(api, site_ids: Sequence[str], report=None) -> List:
    whole = bool(report and report.whole_fleet)
    out = []
    for site_id in site_ids:
        for row in api.risers_on_site(site_id, every_state=whole):
            made = Riser.from_merit(row)
            if made is not None:
                out.append(made)
    return out


def _assessments(api, site_ids: Sequence[str], report=None) -> List:
    return [Assessment.from_merit(row)
            for row in api.search_assessments(list(site_ids))]


def _inspections(api, site_ids: Sequence[str], report=None) -> List:
    return [Inspection.from_merit(row)
            for row in api.inspection_rows(list(site_ids))]


def _operations(api, site_ids: Sequence[str], report=None) -> List:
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

#: The date each collection is newest by, for "the latest" and "the first".
NEWEST_BY = {
    'assessments': 'assessed_date',
    'inspections': 'date',
    'operations': 'latched',
    'daily_reports': 'day',
}

#: What each collection is called in a progress line.
SAID = {
    'risers': 'risers',
    'assessments': 'assessments',
    'inspections': 'inspections',
    'operations': 'wells',
}


def read(api, report: reporting.Report, site_ids: Sequence[str],
         told: Told = None, stop: Stop = None
         ) -> Tuple[List, Dict[str, Dict[str, List]]]:
    """
    (the spine, each linked collection grouped by its join key).

    One read per collection, so linking both assessments and inspections
    to a riser costs one call more, not one per joint.

    Returns empty rather than raising where Merit gives nothing: a report
    over a rig with no assessments is a report of a rig with no
    assessments, which is an answer.
    """
    if report.spine not in SOURCES:
        raise ValueError(f'nothing reads {report.spine!r}')

    _check(stop)
    if told:
        told(f'Reading {SAID.get(report.spine, report.spine)}', 0, 1)
    spine = SOURCES[report.spine](api, site_ids, report)
    logger.info(f'report {report.name!r}: {len(spine)} {report.spine}')

    linked: Dict[str, Dict[str, List]] = {}
    for link in report.links:
        source = link.source
        if source not in SOURCES:
            raise ValueError(f'nothing reads {source!r} yet')
        _check(stop)
        if told:
            told(f'Reading {SAID.get(source, source)}', 0, 1)
        records = SOURCES[source](api, site_ids, report)
        logger.info(f'report {report.name!r}: {len(records)} {source}')
        on = link.on or JOINS.get(source, 'riser_id')
        linked[source] = reporting.group(records, on)
    return spine, linked


def run(api, report: reporting.Report, site_ids: Sequence[str],
        catalogue: Dict[str, reporting.Field], told: Told = None,
        stop: Stop = None) -> List[reporting.Row]:
    """The whole of a run, up to the rows: read, pick, read details, split."""
    spine, linked = read(api, report, site_ids, told=told, stop=stop)
    rows = reporting.pick(report, spine, linked)
    if reporting.needs_detail(report, catalogue):
        rows = deepen(api, report, rows, told=told, stop=stop)
    _check(stop)
    return reporting.expand_rows(report, rows)


def _holder(report: reporting.Report) -> str:
    """Which object in a row is the assessment a detail would be read for."""
    if report.spine == 'assessments':
        return 'spine'
    link = report.link('assessments')
    if link is not None and link.keeps_record:
        return 'link.assessments'
    return ''


def deepen(api, report: reporting.Report, rows: Sequence[reporting.Row],
           told: Told = None, stop: Stop = None) -> List[reporting.Row]:
    """
    The rows with their assessments read whole.

    Done after the rows are picked, so the calls are made for the records
    that survived narrowing rather than for the whole rig -- a report of
    the twelve joints assessed this year costs twelve reads and not four
    hundred.

    Each record is read once however many rows hold it, and the rows are
    given new records rather than having theirs changed: an Assessment is
    frozen, and the first version of this set attributes on it, which
    raised on the first joint of every remaining-life report.
    """
    holder = _holder(report)
    if not holder:
        return list(rows)

    wanted: List = []
    seen = set()
    for row in rows:
        record = row.of(holder)
        mark = getattr(record, 'id', None)
        if record is None or not mark or mark in seen:
            continue
        seen.add(mark)
        wanted.append(record)

    whole: Dict[str, object] = {}
    for position, record in enumerate(wanted, start=1):
        _check(stop)
        if told:
            told('Reading assessment details', position, len(wanted))
        whole[record.id] = _read_whole(api, record)

    out = []
    for row in rows:
        record = row.of(holder)
        mark = getattr(record, 'id', None)
        if mark not in whole:
            out.append(row)
            continue
        if holder == 'spine':
            out.append(dataclasses.replace(row, spine=whole[mark]))
        else:
            out.append(dataclasses.replace(
                row, linked={**row.linked, 'assessments': whole[mark]}))
    return out


def _read_whole(api, record):
    """
    One assessment read whole and merged over the search row in hand.

    Merged rather than swapped, because the search row carries things the
    detail does not -- the type of inspection it came from, the riser's
    rig -- and swapping would empty columns that were already filled.
    Where both say something, the detail is the fuller answer and wins.
    A detail that cannot be read leaves the search row as it was.
    """
    try:
        body = api.get_assessment(record.id)
    except Exception as exc:
        logger.warning(f'could not read assessment {record.id}: {exc}')
        return record
    if not body:
        return record
    try:
        whole = Assessment.from_merit(body)
    except Exception as exc:
        logger.warning(f'could not parse assessment {record.id}: {exc}')
        return record
    return merged(record, whole)


def _empty(value) -> bool:
    return value is None or value == '' or value == [] or value == ()


def merged(held, whole):
    """`whole` over `held`, field by field, where `whole` has something."""
    if type(held) is not type(whole) or not dataclasses.is_dataclass(held):
        return held if _empty(whole) else whole
    changes = {}
    for one in dataclasses.fields(held):
        old = getattr(held, one.name)
        new = getattr(whole, one.name)
        if _empty(new):
            continue
        if dataclasses.is_dataclass(old) and type(old) is type(new):
            changes[one.name] = merged(old, new)
        else:
            changes[one.name] = new
    return dataclasses.replace(held, **changes)


def slow_parts(report: reporting.Report,
               catalogue: Dict[str, reporting.Field]) -> List[str]:
    """What in this report needs a read per record, in words."""
    out = list(reporting.costs(report, catalogue))
    if report.expand and report.expand.over in reporting.DETAIL_LISTS:
        out.append('the welds' if report.expand.over == 'welds'
                   else 'the lines')
    return out


def estimate(report: reporting.Report, catalogue: Dict[str, reporting.Field],
             rigs: int, joints: Optional[int] = None) -> str:
    """
    What this run will ask Merit for, in words, before it is started.

    Said in reads rather than seconds. How long a read takes is Merit's
    business and varies by an order of magnitude between a quiet morning
    and a busy one, and a number of seconds that turns out to be wrong is
    worse than no number at all.
    """
    flat = rigs * (1 + len(report.links))
    slow = slow_parts(report, catalogue) \
        if reporting.needs_detail(report, catalogue) else []
    if not slow:
        return f'{flat} read{"" if flat == 1 else "s"} from Merit'
    if joints is None:
        return (f'{flat} reads, then one per assessment kept, for '
                f'{", ".join(slow)}')
    return (f'{flat} reads, then up to {joints} more for '
            f'{", ".join(slow)}: {flat + joints} in all')
