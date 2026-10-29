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

The file is one for everybody on the deployment, which decides how it is
written. It is replaced whole, never written in place, so a crash part way
leaves the old file rather than half of one; the copy before is kept beside
it as reports.json.bak; and a file that is there but will not read stops
every save rather than being taken for an empty one, which is how one
person's new report used to be written over everybody else's.
"""

import dataclasses
import hashlib
import json
import os
import shutil
import tempfile
import threading
import unicodedata
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Set

from config.settings import settings
from core.logger import logger
from domain.report_fields import LINE_ORDER, migrate
from domain.reporting import THIS_YEAR, Attach, Expand, Narrow, Report

_FILE = 'reports.json'
_lock = threading.RLock()

#: How a saved body is written, marked on every one this version saves.
#: A body without it was saved before the mark existed, and only such a
#: body is put through the migrations below: one of them strips a condition
#: the old builder added unasked, and the same condition chosen on purpose
#: today looks exactly like it.
FORMAT = 2


class Unreadable(Exception):
    """The saved reports are there and cannot be read; nothing is saved."""


class NameTaken(ValueError):
    """Another saved report already has the name."""

    def __init__(self, name: str):
        super().__init__(f'There is already a report called {name}')
        self.name = name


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


def _copy_name(name: str, taken) -> str:
    base = name if name.endswith('(copy)') else f'{name} (copy)'
    return untaken(base, taken)


def copy_of(report: Report, taken) -> Report:
    """
    A report of somebody's own, starting from this one. A new report, so
    without the id of the one it was copied from.
    """
    return dataclasses.replace(report, name=_copy_name(report.name, taken),
                               id='')


def name_problem(name: str) -> str:
    """
    Why this cannot be a report's name, or '' where it can.

    A control character is the one that matters: invisible in the list, it
    makes two names that look the same different, and a line break in a
    name breaks the line the name is shown on.
    """
    if not name or not name.strip():
        return 'A report needs a name.'
    if name != name.strip():
        return 'A report name cannot start or end with a space.'
    if any(unicodedata.category(ch) == 'Cc' for ch in name):
        return ('A report name cannot hold a line break, a tab or another '
                'control character.')
    return ''


def identity(report: Report) -> str:
    """
    Which report this is, whatever it is called now: its id, or for a
    built-in -- which is never renamed -- its name.
    """
    return report.id or f'built-in:{report.name}'


def definition(report: Report) -> str:
    """
    What a report asks for, as a short fingerprint, leaving out its name.

    Equal for a report and the same report renamed, different the moment a
    column or a condition changes -- so a run started before an edit can
    tell it no longer answers the report on screen.
    """
    body = _as_dict(dataclasses.replace(report, name='', id=''))
    body.pop('format', None)
    text = json.dumps(body, sort_keys=True, default=str)
    return hashlib.sha1(text.encode('utf-8')).hexdigest()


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

    out: Dict = {'format': FORMAT, 'name': report.name,
                 'spine': report.spine, 'columns': list(report.columns),
                 'whole_fleet': report.whole_fleet}
    if report.id:
        out['id'] = report.id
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
    if 'format' not in body and expand and \
            expand.get('over') == 'anomalies' and \
            expand.get('where') == [{'field': 'remaining_life',
                                     'present': True}]:
        # Splitting into lines used to add "remaining life is not blank"
        # by itself. Nobody chose it, and it hid the hydraulic lines and
        # every joint never given a remaining life; a split saved with
        # exactly that and nothing else had it from the default. Only a
        # body from before the format mark: the same condition chosen today
        # is somebody's choice, and is kept.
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
        id=str(body.get('id') or ''),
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

    Where the file cannot be read, the ones that ship and nothing else:
    the page still opens, and saving says why it cannot.
    """
    try:
        bodies = _settled()
    except Unreadable:
        return list(BUILT_IN)
    own: List[Report] = []
    for body in bodies:
        try:
            own.append(_as_report(body))
        except Exception as exc:
            logger.warning(f'could not read a saved report: {exc}')
    return own + list(BUILT_IN)


def own(reports: List[Report]) -> List[Report]:
    return [r for r in reports if not is_built_in(r.name)]


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _settled() -> List[Dict]:
    """
    The saved bodies, each with an id and a name of its own -- written back,
    once, where one was not.

    A body carrying a built-in's name, kept by the version that allowed
    replacing one, or another body's name, saved by two people at once
    before names were checked against the file, is a copy: "Monthly
    (copy)". It used to be shown so and stay "Monthly" in the file, so
    deleting the copy on screen deleted nothing, and each edit to it saved
    one more. Now the name on screen is the name in the file.
    """
    with _lock:
        bodies = _read()
        taken: Set[str] = {report.name for report in BUILT_IN}
        out, changed = [], False
        for body in bodies:
            name = str(body.get('name') or 'Untitled')
            if name in taken:
                name = _copy_name(name, taken)
            if name != body.get('name') or not body.get('id'):
                body = dict(body, name=name, id=body.get('id') or _new_id())
                changed = True
            taken.add(name)
            out.append(body)
        if changed:
            try:
                _write(out)
            except Exception as exc:
                logger.warning(f'could not settle the saved reports: {exc}')
        return out


def _read() -> List[Dict]:
    """
    The saved bodies -- or Unreadable, where the file is there and is not
    them.

    Never an empty list for a file that will not parse. The file is every
    report on the deployment, and the first version read a half-written one
    as none: the next person to save anything wrote their one report over
    all the others. An entry that is not a report at all, a hand edit gone
    wrong, is left out rather than allowed to stop every save after it.
    """
    path = _path()
    if not path.exists():
        return []
    try:
        body = json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        logger.error(f'could not read {path}: {exc}')
        raise Unreadable(_unreadable(path)) from exc
    if not isinstance(body, dict) or \
            not isinstance(body.get('reports', []), list):
        logger.error(f'{path} does not hold a list of reports')
        raise Unreadable(_unreadable(path))
    return [one for one in body.get('reports', []) if isinstance(one, dict)]


def _unreadable(path) -> str:
    backup = path.with_name(path.name + '.bak')
    return (f'The saved reports file cannot be read, so nothing was saved '
            f'and it has been left as it is. Somebody looking after the '
            f'server needs to mend {path.name}'
            + (f' or put back {backup.name}, the copy before the last save.'
               if backup.exists() else '.'))


def _is(body: Dict, report_id: str, names: Set[str]) -> bool:
    """
    Whether a saved body is this report: by its id, or -- for one saved
    before ids, which has none -- by one of the names it may have.
    """
    if body.get('id'):
        return body['id'] == report_id
    return body.get('name') in names


def keep(report: Report, replacing: Optional[str] = None,
         new: bool = False) -> Report:
    """
    Save one, and return it as saved: with an id, if it had none.

    It replaces the saved report with its id -- or, saved before ids, the
    one called `replacing`, the name it had before a rename, or its own
    name. A `new` one replaces nothing.

    The name is checked against the file as it is now, under the lock, not
    against the list a page read when it opened. Two people see the reports
    as they were when each looked; checked against that, the second
    person's "Monthly" quietly replaced the first's. NameTaken where
    another report has the name.
    """
    problem = name_problem(report.name)
    if problem:
        raise ValueError(problem)
    if is_built_in(report.name):
        raise ValueError(f'{report.name!r} ships with the app; copy it to '
                         f'change it')
    with _lock:
        bodies = _read()
        made = report if report.id and not new \
            else dataclasses.replace(report, id=_new_id())
        names = set() if new else {replacing or report.name}
        this_one = report.id if not new else ''

        def same(body):
            return not new and _is(body, this_one, names)

        if any(b.get('name') == made.name and not same(b) for b in bodies):
            raise NameTaken(made.name)
        # In its place, so editing a report does not move it in the list.
        held, placed = [], False
        for body in bodies:
            if not same(body):
                held.append(body)
            elif not placed:
                held.append(_as_dict(made))
                placed = True
        if not placed:
            held.append(_as_dict(made))
        _write(held)
    logger.info(f'report {made.name!r} saved')
    return made


def keep_new(report: Report) -> Report:
    """
    A new report saved under its name, or the first after it nobody has
    -- "Every riser 2" -- among the reports in the file as it is now, not
    as a page last saw it.
    """
    with _lock:
        taken = {str(b.get('name')) for b in _read()} \
            | {r.name for r in BUILT_IN}
        return keep(dataclasses.replace(report,
                                        name=untaken(report.name, taken)),
                    new=True)


def drop(name: str, report_id: str = '') -> None:
    """
    Forget one: the one with this id, or without one, this name. A built-in
    cannot be forgotten: it is in the code.
    """
    with _lock:
        bodies = _read()
        _write([b for b in bodies
                if not (_is(b, report_id, {name}) if report_id
                        else b.get('name') == name)])
    logger.info(f'report {name!r} dropped')


def _write(bodies: List[Dict]) -> None:
    """
    The file replaced whole, the one before kept as reports.json.bak.

    Written beside it and moved over it in one step, so a crash or a full
    disk part way leaves the old file, never half of a new one. The copy
    is of a file just read whole -- every caller reads before it writes --
    so it is the last good one.
    """
    path = _path()
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix=f'{path.name}.',
                                        suffix='.tmp', dir=path.parent)
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            out.write(json.dumps({'reports': bodies}, indent=2))
            out.flush()
            os.fsync(out.fileno())
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + '.bak'))
        os.replace(temp, path)
        temp = None
    except Exception as exc:
        logger.error(f'could not write {path}: {exc}')
        raise
    finally:
        if temp is not None:
            try:
                os.unlink(temp)
            except OSError:
                pass
