"""
Reports people keep, and the ones this ships with.

A report is a definition, not a form somebody refills. "The monthly overdue
list" should be a thing you run, and a thing a colleague can run and get the
same columns from -- which is the difference between this and an export
button.

They live in DATA_DIR, which a deployment points at a volume, beside the
certificate number codes. The ones below ship with the app: they are the
reports that existed as standalone scripts before this page did, and they
are here so somebody opening the page for the first time has something to
run rather than a blank builder and a decision to make.

The ones that ship are read-only. The first version let a saved report
take a built-in's name and replace it, so one person adjusting "Latest
confirmed assessment" changed it for everyone sharing the volume, under the
same name, with nothing to say it had been changed. Now a built-in is
copied to be changed, and the copy is plainly somebody's own.
"""

import dataclasses
import json
import threading
from datetime import datetime
from typing import Dict, List, Optional

from config.settings import settings
from core.logger import logger
from domain.report_fields import LINE_ORDER, migrate
from domain.reporting import THIS_YEAR, Attach, Expand, Narrow, Report

_FILE = 'reports.json'
_lock = threading.RLock()


# ------------------------------------------------------------- the presets

MAJOR_LINES = LINE_ORDER[:4]

BUILT_IN: List[Report] = [
    Report(
        name='Risers inspected this year',
        spine='risers',
        links=(Attach('inspections', on='riser.id',
                      where=(Narrow('date', year=THIS_YEAR),),
                      reduce='exists', by='date'),),
        columns=('risers.joint_number', 'risers.serial_number',
                 'risers.site_name', 'inspections.found',
                 'inspections.count'),
    ),
    Report(
        name='Risers with a major inspection this year',
        spine='risers',
        links=(Attach('inspections', on='riser.id',
                      where=(Narrow('type', among=('MAJOR',)),
                             Narrow('date', year=THIS_YEAR)),
                      reduce='latest', by='date'),),
        columns=('risers.joint_number', 'risers.serial_number',
                 'risers.site_name', 'inspections.date',
                 'inspections.created_by', 'inspections.status'),
    ),
    Report(
        name='Latest confirmed assessment',
        spine='risers',
        links=(Attach('assessments', on='riser_id',
                      where=(Narrow('status_name', among=('CONFIRMED',)),),
                      reduce='latest', by='assessed_date'),),
        columns=('risers.joint_number', 'risers.serial_number',
                 'risers.site_name', 'assessments.assessed_date',
                 'assessments.assessor', 'assessments.inspection_type',
                 'assessments.present_riser_status_name'),
    ),
    Report(
        name='Latest remaining life per line',
        spine='risers',
        # Not the latest assessment: that is often an annual with no
        # remaining life on it, and every line would come out blank. For
        # each line, the latest that has one for that line -- whatever kind
        # of inspection it came from, which Merit does not reliably say --
        # so a line re-measured on its own is read from the re-measurement.
        links=(Attach('assessments', on='riser_id',
                      where=(Narrow('status_name', among=('CONFIRMED',)),
                             Narrow('anomalies.remaining_life',
                                    present=True)),
                      reduce='latest', by='assessed_date', per_part=True),),
        expand=Expand(over='anomalies', order=LINE_ORDER, order_on='part'),
        columns=('risers.site_name', 'risers.joint_number',
                 'assessments.assessed_date', 'lines.part',
                 'lines.remaining_life', 'lines.severity'),
    ),
    Report(
        name='Major assessments this year',
        spine='assessments',
        where=(Narrow('inspection_type', among=('MAJOR',)),
               Narrow('assessed_date', year=THIS_YEAR)),
        columns=('risers.site_name', 'risers.joint_number',
                 'risers.serial_number', 'assessments.assessed_date',
                 'assessments.assessor', 'assessments.status_name'),
    ),
]


def for_running(report: Report, year: int) -> Report:
    """
    The report with `this year` resolved to a real one.

    A condition resolves it by itself when it is checked; this pins it for
    a run that might straddle midnight on the 31st, so the rows read early
    and the rows read late are about the same year.
    """
    def fixed(rules):
        return tuple(dataclasses.replace(r, year=year)
                     if r.year == THIS_YEAR else r for r in rules)

    links = tuple(dataclasses.replace(link, where=fixed(link.where))
                  for link in report.links)
    expand = report.expand
    if expand:
        expand = dataclasses.replace(expand, where=fixed(expand.where))
    return dataclasses.replace(report, links=links, expand=expand,
                               where=fixed(report.where))


def is_built_in(name: str) -> bool:
    return any(report.name == name for report in BUILT_IN)


def untaken(wanted: str, taken) -> str:
    """`wanted`, or the first of "wanted 2", "wanted 3"... nobody has."""
    taken = set(taken)
    if wanted not in taken:
        return wanted
    for number in range(2, 500):
        if f'{wanted} {number}' not in taken:
            return f'{wanted} {number}'
    return f'{wanted} {datetime.now():%H%M%S}'


def copy_of(report: Report, taken) -> Report:
    """A report of somebody's own, starting from this one."""
    base = report.name if report.name.endswith('(copy)') \
        else f'{report.name} (copy)'
    return dataclasses.replace(report, name=untaken(base, taken))


# ------------------------------------------------------- reading and saving

def _rule_dict(rule: Narrow) -> Dict:
    out = {}
    for one in dataclasses.fields(rule):
        value = getattr(rule, one.name)
        if value is None or value == () or (one.name == 'negate'
                                             and not value):
            continue
        if isinstance(value, datetime):
            value = value.isoformat()
        elif isinstance(value, tuple):
            value = list(value)
        out[one.name] = value
    return out


def _rule(body: Dict) -> Narrow:
    known = {f.name for f in dataclasses.fields(Narrow)}
    made = {k: v for k, v in body.items() if k in known}
    for name in ('after', 'before'):
        if isinstance(made.get(name), str):
            made[name] = datetime.fromisoformat(made[name])
    if isinstance(made.get('among'), list):
        made['among'] = tuple(made['among'])
    return Narrow(**made)


def _as_dict(report: Report) -> Dict:
    def rules(items):
        return [_rule_dict(r) for r in items]

    out: Dict = {'name': report.name, 'spine': report.spine,
                 'columns': list(report.columns),
                 'whole_fleet': report.whole_fleet}
    if report.where:
        out['where'] = rules(report.where)
    if report.links:
        out['links'] = [{'source': a.source, 'on': a.on, 'to': a.to,
                         'reduce': a.reduce, 'by': a.by,
                         'required': a.required, 'per_part': a.per_part,
                         'where': rules(a.where)}
                        for a in report.links]
    if report.expand:
        e = report.expand
        out['expand'] = {'over': e.over, 'of': e.of, 'where': rules(e.where),
                         'order': list(e.order), 'order_on': e.order_on}
    return out


def _each_line(link: Dict) -> Dict:
    """
    A link saved when picking a record per line was asked differently:
    "each line's latest" (with a `reading`), then conditions on "this line"
    written `line.`. Both are the latest, each line from its own record,
    with the condition on the line's field.
    """
    where = list(link.get('where') or [])
    said = any(str(one.get('field', '')).startswith('line.') for one in where)
    if link.get('reduce') != 'latest_each' and not said:
        return link
    where = [dict(one, field='anomalies.' + one['field'][len('line.'):])
             if str(one.get('field', '')).startswith('line.') else one
             for one in where]
    if link.get('reduce') == 'latest_each' and not said:
        where.append({'field': 'anomalies.'
                      + (link.get('reading') or 'remaining_life'),
                      'present': True})
    reduce = 'latest' if link.get('reduce') == 'latest_each' \
        else link.get('reduce', 'latest')
    return dict(link, reduce=reduce, where=where, per_part=True)


def _as_report(body: Dict) -> Report:
    def rules(items):
        return tuple(_rule(one) for one in (items or []))

    expand = body.get('expand')
    if expand and expand.get('over') == 'anomalies' and \
            expand.get('where') == [{'field': 'remaining_life',
                                     'present': True}]:
        # Splitting into lines used to add "remaining life is not blank"
        # by itself. Nobody chose it, and it hid the hydraulic lines and
        # every joint never given a remaining life; a split saved with
        # exactly that and nothing else had it from the default.
        expand = dict(expand, where=[])
    spine = str(body.get('spine') or 'risers')
    # The first version linked one collection, as `attach`, and left out
    # rows with none of it for the whole report, as `keep_all`.
    bodies = list(body.get('links') or [])
    bodies = [_each_line(one) for one in bodies]
    if body.get('attach'):
        bodies = [dict(body['attach'],
                       required=not body.get('keep_all', True))]
    links = tuple(
        Attach(source=one['source'], on=one.get('on', ''),
               to=one.get('to', 'id'),
               where=rules(one.get('where')),
               reduce=one.get('reduce', 'latest'), by=one.get('by', ''),
               required=bool(one.get('required', False)),
               per_part=bool(one.get('per_part', False)))
        for one in bodies)
    first = links[0].source if links else ''
    columns = []
    for key in body.get('columns') or ():
        made = migrate(key, spine, first,
                       expand.get('over', '') if expand else '')
        if made is None:
            logger.warning(f'report {body.get("name")!r}: column {key!r} '
                           f'is no longer a field, left out')
        elif made not in columns:
            columns.append(made)
    return Report(
        name=str(body.get('name') or 'Untitled'),
        spine=spine,
        columns=tuple(columns),
        whole_fleet=bool(body.get('whole_fleet', False)),
        where=rules(body.get('where')),
        links=links,
        expand=Expand(over=expand['over'],
                      of='' if expand.get('of') == 'attached'
                      else expand.get('of', ''),
                      where=rules(expand.get('where')),
                      order=tuple(expand.get('order') or ()),
                      order_on=expand.get('order_on', '')) if expand else None,
    )


def _path():
    return settings.DATA_DIR / _FILE


def mine() -> List[Report]:
    """
    Somebody's own reports, then the ones that ship.

    A saved report carrying a built-in's name -- kept by the version that
    allowed replacing one -- is kept as a copy rather than lost or allowed
    to shadow the original.
    """
    own: List[Report] = []
    taken = {report.name for report in BUILT_IN}
    for body in _read():
        try:
            made = _as_report(body)
        except Exception as exc:
            logger.warning(f'could not read a saved report: {exc}')
            continue
        if made.name in taken:
            made = copy_of(made, taken)
        taken.add(made.name)
        own.append(made)
    return own + list(BUILT_IN)


def own(reports: List[Report]) -> List[Report]:
    return [r for r in reports if not is_built_in(r.name)]


def _read() -> List[Dict]:
    path = _path()
    if not path.exists():
        return []
    try:
        body = json.loads(path.read_text(encoding='utf-8'))
        return body.get('reports', []) if isinstance(body, dict) else []
    except Exception as exc:
        logger.error(f'could not read {path}: {exc}')
        return []


def keep(report: Report, replacing: Optional[str] = None) -> None:
    """
    Save one, replacing any of the same name -- or of `replacing`, which is
    the name it had before somebody renamed it.
    """
    if is_built_in(report.name):
        raise ValueError(f'{report.name!r} ships with the app; copy it to '
                         f'change it')
    with _lock:
        gone = {report.name, replacing or report.name}
        held = [b for b in _read() if b.get('name') not in gone]
        held.append(_as_dict(report))
        _write(held)
    logger.info(f'report {report.name!r} saved')


def drop(name: str) -> None:
    """Forget one. A built-in cannot be forgotten: it is in the code."""
    with _lock:
        _write([b for b in _read() if b.get('name') != name])
    logger.info(f'report {name!r} dropped')


def _write(bodies: List[Dict]) -> None:
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'reports': bodies}, indent=2),
                        encoding='utf-8')
    except Exception as exc:
        logger.error(f'could not write {path}: {exc}')
        raise
