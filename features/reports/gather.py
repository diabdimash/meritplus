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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from core import sites
from core.logger import logger
from domain import reporting
from domain.assessment import Assessment
from domain.bolts import BoltInsert, BoltInspection
from domain.library import LibraryDocument
from domain.model import Inspection, Riser
from domain.operations import DailyReport, Operation
from domain.report_fields import is_detail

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
    """
    Every riser on the rigs: one search a rig, several at once.

    A rig at a time rather than one search for them all. Merit sorts a
    riser search by joint number, which every rig repeats, and a sort with
    ties is the one its paging has been seen to come up short on; a rig is
    a few hundred joints, one page. One after another, fifty-two rigs were
    fifty-two waits end to end, so they go together where the client can,
    and come back rig by rig in the order asked.
    """
    whole = bool(report and report.whole_fleet)

    def one(site_id):
        return [made for made in (Riser.from_merit(row) for row
                                  in api.risers_on_site(site_id,
                                                        every_state=whole))
                if made is not None]

    return [riser for lot in _each(api, list(site_ids), one)
            for riser in lot]


def _assessments(api, site_ids: Sequence[str], report=None) -> List:
    return [Assessment.from_merit(row)
            for row in api.search_assessments(list(site_ids))]


def _inspections(api, site_ids: Sequence[str], report=None) -> List:
    return [Inspection.from_merit(row)
            for row in api.inspection_rows(list(site_ids))]


def _operations(api, site_ids: Sequence[str], report=None) -> List:
    return [Operation.from_merit(row)
            for row in api.search_operations(list(site_ids))]


def _rig_names() -> Dict[str, str]:
    """Site id to the rig's own name, without the account a picker adds."""
    try:
        named = {site.id: site.name for site in sites.sites()}
    except Exception:
        named = {}
    # The picker's labels, for any site the roster does not name: a label
    # with its account in brackets is better than an id.
    return {**sites.options(), **named}


def _library(api, site_ids: Sequence[str], report=None) -> List:
    """
    Every document on the rigs, one search a rig.

    Asked rig by rig because the row carries no rig: asked for several at
    once, every document would come back with nobody able to say where it
    is. Asked at once rather than one after another where the client can.
    """
    names = _rig_names()

    def one(site_id):
        rig = names.get(site_id, site_id)
        return [LibraryDocument.from_merit(row, rig=rig)
                for row in api.search_library([site_id])]

    found = _each(api, list(site_ids), one)
    return [doc for lot in found for doc in lot if doc is not None]


def _bolts(api, site_ids: Sequence[str], report=None) -> List:
    return [made for made in (BoltInsert.from_merit(row) for row
                              in api.search_bolt_assets(list(site_ids)))
            if made is not None]


def _bolt_inspections(api, site_ids: Sequence[str], report=None) -> List:
    return [made for made in (BoltInspection.from_merit(row) for row
                              in api.search_bolt_inspections(list(site_ids),
                                                             count=500))
            if made is not None]


#: Each collection, and the one call that reads it for a set of rigs.
SOURCES: Dict[str, Callable] = {
    'risers': _risers,
    'assessments': _assessments,
    'inspections': _inspections,
    'operations': _operations,
    'library': _library,
    'bolts': _bolts,
    'bolt_inspections': _bolt_inspections,
}


def _certificates(api, spine: Sequence, told: Told = None,
                  stop: Stop = None) -> List:
    """
    Each riser's certificate, read off the riser: one read a joint.

    The library search cannot say which joint a document is for, and the
    riser record can -- `attachment`, the one document Merit holds against
    it as current. So this is the slow way, said so before the run, and
    done for the joints the report has rather than the whole rig.
    """
    def one(riser):
        try:
            body = api.get_riser_info(riser.id) or {}
        except Exception as exc:
            logger.warning(f'could not read riser {riser.id}: {exc}')
            return None
        return LibraryDocument.from_merit(
            body.get('attachment'), rig=getattr(riser, 'site_name', ''),
            riser_id=riser.id)

    found = _each(api, [r for r in spine if getattr(r, 'id', '')], one,
                  told=told, what='Reading each riser\'s certificate',
                  stop=stop)
    return [doc for doc in found if doc is not None]


#: Linked collections read per record of the rows rather than per rig.
def _daily_reports(api, spine: Sequence, told: Told = None,
                   stop: Stop = None) -> List:
    """
    Each well's daily readings: one read a well, a year of days each.

    Per well because that is how Merit answers -- getDailyReports takes an
    operation -- which puts this between the searches, a read a rig, and a
    record's detail, a read a record.
    """
    def one(well):
        try:
            rows = api.get_daily_reports(well.id) or []
        except Exception as exc:
            logger.warning(f'could not read days of well {well.id}: {exc}')
            return []
        return [DailyReport.from_merit(row, well.id) for row in rows]

    found = _each(api, [w for w in spine if getattr(w, 'id', '')], one,
                  told=told, what='Reading each well\'s daily readings',
                  stop=stop)
    return [day for lot in found for day in lot]


PER_RECORD: Dict[str, Callable] = {
    'certificates': _certificates,
    'daily_reports': _daily_reports,
}

#: What a linked record joins on -- its side, then the row's side. The
#: definition may say otherwise; this is what it means when it does not.
JOINS = {
    'assessments': 'riser_id',
    'inspections': 'riser.id',
    'operations': 'rig_name',
    'certificates': 'riser_id',
    'bolt_inspections': 'bolt_id',
    'daily_reports': 'operation_id',
}
LINK_TO = {
    # A well is the rig's, so a riser finds its rig's wells by the rig.
    'operations': 'site_name',
}

#: The date each collection is newest by, for "the latest" and "the first".
NEWEST_BY = {
    'assessments': 'assessed_date',
    'inspections': 'date',
    'operations': 'latched',
    'certificates': 'issued',
    'library': 'created',
    'bolt_inspections': 'date',
    'daily_reports': 'day',
}

#: What each collection is called in a progress line.
SAID = {
    'risers': 'risers',
    'assessments': 'assessments',
    'inspections': 'inspections',
    'operations': 'wells',
    'library': 'the library',
    'bolts': 'bolts and inserts',
    'bolt_inspections': 'bolt and insert inspections',
    'daily_reports': 'daily readings',
}

#: How many reads go at once where the client can run them together.
AT_ONCE = 8


def _each(api, items: Sequence, one: Callable, told: Told = None,
          what: str = '', stop: Stop = None) -> List:
    """
    `one` for every item, in order, a handful at once where the client can.

    In lots, so a cancel is noticed between them and the progress line
    moves; one after another where the client cannot run reads together,
    which is every fake in the tests.
    """
    out: List = []
    spread = getattr(api, 'spread', None) if hasattr(api, 'spread') else None
    step = AT_ONCE if spread else 1
    for start in range(0, len(items), step):
        _check(stop)
        lot = items[start:start + step]
        if told and what:
            told(what, start + len(lot), len(items))
        if spread and len(lot) > 1:
            out.extend(spread([lambda item=item: one(item) for item in lot]))
        else:
            out.extend(one(item) for item in lot)
    return out


def read(api, report: reporting.Report, site_ids: Sequence[str],
         told: Told = None, stop: Stop = None
         ) -> Tuple[List, Dict[str, Dict[str, List]]]:
    """
    (the spine, each linked collection grouped by its join key).

    One read per collection, so linking both assessments and inspections
    to a riser costs one call more, not one per joint. A riser's
    certificate is the exception, read riser by riser.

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
        _check(stop)
        if source in PER_RECORD:
            records = PER_RECORD[source](api, report.narrowed(spine),
                                         told=told, stop=stop)
        elif source in SOURCES:
            if told:
                told(f'Reading {SAID.get(source, source)}', 0, 1)
            records = SOURCES[source](api, site_ids, report)
        else:
            raise ValueError(f'nothing reads {source!r} yet')
        logger.info(f'report {report.name!r}: {len(records)} {source}')
        on = link.on or JOINS.get(source, 'riser_id')
        linked[source] = reporting.group(records, on)
    return spine, linked


def run(api, report: reporting.Report, site_ids: Sequence[str],
        catalogue: Dict[str, reporting.Field], told: Told = None,
        stop: Stop = None) -> List[reporting.Row]:
    """
    The whole of a run, up to the rows: read, choose the linked records a
    condition on their detail decides, pick, read details, split.
    """
    spine, linked = read(api, report, site_ids, told=told, stop=stop)
    cache: Dict[str, Any] = {}
    linked = _chosen_by_detail(api, report, spine, linked, told, stop, cache)
    rows = reporting.pick(report, spine, linked)
    if reporting.needs_detail(report, catalogue):
        rows = deepen(api, report, rows, catalogue, told=told, stop=stop,
                      cache=cache)
    _check(stop)
    return reporting.expand_rows(report, rows)


#: The records with a detail to read, and how: the client's call, the
#: parser, and what the progress line says.
DETAILS = {
    'assessments': ('get_assessment', Assessment.from_merit,
                    'Reading assessment details'),
    'bolts': ('get_bolt_asset', BoltInsert.from_merit,
              'Reading bolt and insert details'),
    'risers': ('get_riser_info', Riser.from_merit, 'Reading riser details'),
    'inspections': ('get_inspection_detail', Inspection.from_merit,
                    'Reading inspection details'),
}

#: The most records read for one row looking for the latest -- or first --
#: that passes a condition only the detail can answer. Enough to get back
#: past a run of annuals to the major before them; a cap so a joint that
#: never had what is asked for does not read its whole life. Said before
#: the run.
MOST_PER_JOINT = 6


def detail_rules(link: reporting.Attach) -> List[reporting.Narrow]:
    """
    A link's conditions on the record as a whole that only its detail can
    answer. Conditions on the row's own line are the detail's too, and are
    read for line by line -- see `_wanted_lines`.
    """
    return [rule for rule in link.record_rules
            if is_detail(link.source, rule.field)]


#: The lines a joint is read until it has, for a condition on the row's own
#: line, where the split does not name them. The four every riser joint
#: carries; the hydraulic lines are taken if they turn up on the way but
#: not waited for, since many joints have none to find.
WANTED_LINES = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost')


def _wanted_lines(report: reporting.Report) -> set:
    """
    The lines a condition on the row's own line has to find before a
    joint's reading stops: the ones the split keeps by name, or the four
    main lines where it keeps them all.
    """
    from domain.report_fields import LINE_ORDER
    expand = report.expand
    if expand is None:
        return set()
    if expand.over == 'welds':
        return {name.casefold() for name in expand.order}
    if expand.over == 'parts':
        # No fixed list of an inspection's parts to wait for: read on to
        # the cap, and each part takes the newest it was found in.
        return None
    named = expand.order_on or 'part'
    by_name = [rule for rule in expand.where if rule.field == named]
    names = [name for name in LINE_ORDER
             if all(rule.holds(reporting._Blank(**{named: name}))
                    for rule in by_name)] if by_name else WANTED_LINES
    return {name.casefold() for name in names}


def _chosen_by_detail(api, report: reporting.Report, spine: Sequence,
                      linked: Dict[str, Dict[str, List]], told: Told,
                      stop: Stop, cache: Dict[str, Any]
                      ) -> Dict[str, Dict[str, List]]:
    """
    Each linked collection with the records a condition on their detail
    decides, read whole.

    "The latest assessment where a line has a remaining life" cannot be
    answered from the search rows, which carry no lines: the newest is
    often an annual with nothing on them. So a row's candidates are read
    whole, newest first, and the first that passes is the one -- usually
    the second or third, the major behind the annuals. "Every", "whether
    there is any" and "how many" have to look at them all.

    The conditions the search row can answer are applied first, so only
    candidates that could pass are read.
    """
    out = dict(linked)
    rows = report.narrowed(spine)
    for link in report.links:
        slow = detail_rules(link)
        per_line = link.per_part and report.expand is not None
        if not (slow or per_line) or link.source not in DETAILS:
            continue
        call, parse, _ = DETAILS[link.source]
        fast = [rule for rule in link.record_rules if rule not in slow]
        wanted = _wanted_lines(report) if per_line else set()
        grouped = linked.get(link.source, {})
        keys: List[str] = []
        for one in rows:
            key = reporting._key(reporting._get(link.to)(one))
            if key in grouped and key not in keys:
                keys.append(key)

        def one(key, link=link, slow=slow, fast=fast, grouped=grouped,
                call=call, parse=parse, per_line=per_line, wanted=wanted):
            candidates = [record for record in grouped[key]
                          if reporting.all_hold(fast, record)]
            if per_line and link.reduce in ('latest', 'first'):
                # A record per line: read on, in order, until every wanted
                # line has passed its condition in one of them.
                ordered = [r for _, r in reporting._dated(candidates,
                                                          link.by)]
                if link.reduce == 'latest':
                    ordered.reverse()
                expand = report.expand
                kept, covered = [], set()
                for record in ordered[:MOST_PER_JOINT]:
                    whole = _read_cached(api, record, call, parse, cache)
                    if not reporting.all_hold(slow, whole):
                        continue
                    kept.append(whole)
                    covered |= {expand.name_of(part) for part
                                in reporting._get(expand.over)(whole) or []
                                if expand.keeps(part)
                                and reporting.line_holds(part, link)}
                    if wanted is not None and wanted <= covered:
                        break
                return kept
            if link.reduce in ('latest', 'first'):
                ordered = [r for _, r in reporting._dated(candidates,
                                                          link.by)]
                if link.reduce == 'latest':
                    ordered.reverse()
                for record in ordered[:MOST_PER_JOINT]:
                    whole = _read_cached(api, record, call, parse, cache)
                    if reporting.all_hold(slow, whole):
                        return [whole]
                return []
            kept = []
            for record in candidates:
                whole = _read_cached(api, record, call, parse, cache)
                if reporting.all_hold(slow, whole):
                    kept.append(whole)
            return kept

        thing = SAID.get(link.source, link.source)
        order = 'newest first' if link.reduce == 'latest' else \
            'oldest first' if link.reduce == 'first' else 'every one'
        found = _each(api, keys, one, told=told,
                      what=f'Reading {thing} {order}, for their conditions',
                      stop=stop)
        out[link.source] = {**grouped, **dict(zip(keys, found))}
    return out


def _holder(report: reporting.Report, source: str = 'assessments') -> str:
    """Which object in a row is the `source` record a detail is read for."""
    if report.spine == source:
        return 'spine'
    link = report.link(source)
    if link is not None and link.keeps_record:
        return f'link.{source}'
    if source == 'risers' and report.spine in reporting.HOLDS_RISER:
        # An assessment or an inspection carries the riser it is about.
        return 'spine.riser'
    return ''


def _wants_detail(report: reporting.Report, source: str,
                  catalogue: Dict[str, reporting.Field]) -> bool:
    if any(key in catalogue and catalogue[key].costly
           and catalogue[key].source == source for key in report.columns):
        return True
    # A split over lists only the detail has -- an assessment's lines, an
    # inspection's parts -- needs the record that carries them read whole.
    return bool(report.expand
                and report.expand.over in reporting.DETAIL_LISTS
                and reporting.SPLITS_FROM.get(report.expand.over) == source)


def deepen(api, report: reporting.Report, rows: Sequence[reporting.Row],
           catalogue: Optional[Dict[str, reporting.Field]] = None,
           told: Told = None, stop: Stop = None,
           cache: Optional[Dict[str, Any]] = None) -> List[reporting.Row]:
    """
    The rows with their records read whole, where the report needs it.

    Done after the rows are picked, so the calls are made for the records
    that survived narrowing rather than for the whole rig -- a report of
    the twelve joints assessed this year costs twelve reads and not four
    hundred. A record already read whole to answer a condition is not read
    again.

    Each record is read once however many rows hold it, and the rows are
    given new records rather than having theirs changed: an Assessment is
    frozen, and the first version of this set attributes on it, which
    raised on the first joint of every remaining-life report.
    """
    if catalogue is None:
        from domain.report_fields import FIELDS as catalogue
    cache = {} if cache is None else cache
    out = list(rows)
    for source, (call, parse, what) in DETAILS.items():
        holder = _holder(report, source)
        if not holder or not _wants_detail(report, source, catalogue):
            continue
        out = _deepened(api, out, holder, source, call, parse, what,
                        told, stop, cache)
    return out


def _deepened(api, rows, holder, source, call, parse, what, told, stop,
              cache):
    wanted: List = []
    seen = set()
    for row in rows:
        record = row.of(holder)
        mark = getattr(record, 'id', None)
        if record is None or not mark or mark in seen:
            continue
        seen.add(mark)
        wanted.append(record)

    read_whole = _each(api, wanted,
                       lambda record: _read_cached(api, record, call, parse,
                                                   cache),
                       told=told, what=what, stop=stop)
    whole = {record.id: made for record, made in zip(wanted, read_whole)}

    out = []
    for row in rows:
        record = row.of(holder)
        mark = getattr(record, 'id', None)
        if mark not in whole:
            out.append(row)
        elif holder == 'spine':
            out.append(dataclasses.replace(row, spine=whole[mark]))
        elif holder == 'spine.riser':
            out.append(dataclasses.replace(
                row, spine=dataclasses.replace(row.spine, riser=whole[mark])))
        else:
            out.append(dataclasses.replace(
                row, linked={**row.linked, source: whole[mark]}))
    return out


def _read_cached(api, record, call, parse, cache: Dict[str, Any]):
    """A record read whole once per run, however many times it is asked."""
    mark = getattr(record, 'id', None)
    if mark in cache:
        return cache[mark]
    whole = _read_whole(api, record, call, parse)
    if mark:
        cache[mark] = whole
    return whole


def _read_whole(api, record, call: str = 'get_assessment',
                parse: Callable = Assessment.from_merit):
    """
    One record read whole and merged over the search row in hand.

    Merged rather than swapped, because the search row carries things the
    detail does not -- the type of inspection an assessment came from, a
    bolt's state -- and swapping would empty columns that were already
    filled. Where both say something, the detail is the fuller answer and
    wins. A detail that cannot be read leaves the search row as it was.
    """
    try:
        body = getattr(api, call)(record.id)
    except Exception as exc:
        logger.warning(f'could not read {record.id}: {exc}')
        return record
    if not body:
        return record
    try:
        whole = parse(body)
    except Exception as exc:
        logger.warning(f'could not parse {record.id}: {exc}')
        return record
    return merged(record, whole) if whole is not None else record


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
    for link in report.links:
        if detail_rules(link) or link.per_part:
            thing = SAID.get(link.source, link.source)
            out.append(f'the conditions on the {thing}, up to '
                       f'{MOST_PER_JOINT} a joint '
                       + ('newest first' if link.reduce == 'latest' else
                          'oldest first' if link.reduce == 'first' else
                          '(every one)'))
    if report.expand and report.expand.over in reporting.DETAIL_LISTS:
        out.append({'welds': 'the welds', 'parts': 'the parts'}.get(
            report.expand.over, 'the lines'))
    if report.link('certificates'):
        out.append("each riser's certificate")
    if report.link('daily_reports'):
        out.append("each well's daily readings")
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
    per_rig = [link for link in report.links if link.source not in PER_RECORD]
    flat = rigs * (1 + len(per_rig))
    slow = slow_parts(report, catalogue)
    if not slow:
        return f'{flat} read{"" if flat == 1 else "s"} from Merit'
    if joints is None:
        return (f'{flat} read{"" if flat == 1 else "s"}, then one per '
                f'record for '
                f'{", ".join(slow)}')
    return (f'{flat} read{"" if flat == 1 else "s"}, then up to {joints} '
            f'more for '
            f'{", ".join(slow)}: {flat + joints} in all')
