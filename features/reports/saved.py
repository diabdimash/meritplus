"""
Reports people keep, and the ones this ships with.

A report is a definition, not a form somebody refills. "The monthly overdue
list" should be a thing you run, and a thing a colleague can run and get the
same columns from -- which is the difference between this and an export
button.

They live in DATA_DIR, which a deployment points at a volume, beside the
certificate number codes. The ones below ship with the app: they are the
four that existed as standalone scripts before this page did, and they are
here so somebody opening the page for the first time has something to run
rather than a blank builder and a decision to make.
"""

import json
import threading
from typing import Dict, List, Optional

from config.settings import settings
from core.logger import logger
from domain.reporting import Attach, Expand, Narrow, Report

_FILE = 'reports.json'
_lock = threading.RLock()


# ------------------------------------------------------------- the presets

MAJOR_LINES = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost')

BUILT_IN: List[Report] = [
    Report(
        name='Risers inspected this year',
        spine='risers',
        attach=Attach('inspections', on='riser.id',
                      where=(Narrow('date', year=0),),
                      reduce='exists', by='date'),
        columns=('spine.joint_number', 'spine.serial_number',
                 'spine.site_name', 'match.exists', 'match.count'),
    ),
    Report(
        name='Risers with a major inspection this year',
        spine='risers',
        attach=Attach('inspections', on='riser.id',
                      where=(Narrow('type', equals='Major'),
                             Narrow('date', year=0)),
                      reduce='latest', by='date'),
        columns=('spine.joint_number', 'spine.serial_number',
                 'spine.site_name', 'match.exists',
                 'attached.date', 'attached.created_by'),
    ),
    Report(
        name='Latest confirmed assessment',
        spine='risers',
        attach=Attach('assessments', on='riser_id',
                      where=(Narrow('status_name', equals='Confirmed'),),
                      reduce='latest', by='assessed_date'),
        columns=('spine.joint_number', 'spine.serial_number',
                 'spine.site_name', 'attached.assessed_date',
                 'attached.assessor', 'attached.present_riser_status_name'),
    ),
    Report(
        name='Remaining life by line',
        spine='risers',
        attach=Attach('assessments', on='riser_id',
                      where=(Narrow('status_name', equals='Confirmed'),),
                      reduce='latest', by='assessed_date'),
        expand=Expand(over='anomalies',
                      where=(Narrow('remaining_life', present=True),),
                      order=MAJOR_LINES, order_on='part'),
        columns=('spine.site_name', 'spine.joint_number',
                 'attached.assessed_date', 'part.part',
                 'part.remaining_life', 'part.severity'),
    ),
]

#: A year of 0 means "whichever year it is when this runs", so a report
#: called "this year" keeps being about this year. Written as a number
#: rather than left out, because a filter nobody can see is worse than one
#: that needs explaining.
THIS_YEAR = 0


def for_running(report: Report, year: int) -> Report:
    """The report with `this year` resolved to a real one."""
    def fixed(rules):
        return tuple(
            Narrow(r.field, r.equals, r.among, r.after, r.before,
                   year if r.year == THIS_YEAR else r.year, r.present)
            for r in rules)

    attach = report.attach
    if attach and any(r.year == THIS_YEAR for r in attach.where):
        attach = Attach(attach.source, attach.on, attach.to,
                        fixed(attach.where), attach.reduce, attach.by)
    return Report(report.name, report.spine, report.columns, attach,
                  report.expand, fixed(report.where), report.keep_all)


# ------------------------------------------------------- reading and saving

def _as_dict(report: Report) -> Dict:
    def rules(items):
        return [{k: v for k, v in vars(r).items() if v is not None and v != ()}
                for r in items]

    out: Dict = {'name': report.name, 'spine': report.spine,
                 'columns': list(report.columns), 'keep_all': report.keep_all}
    if report.where:
        out['where'] = rules(report.where)
    if report.attach:
        a = report.attach
        out['attach'] = {'source': a.source, 'on': a.on, 'to': a.to,
                         'reduce': a.reduce, 'by': a.by,
                         'where': rules(a.where)}
    if report.expand:
        e = report.expand
        out['expand'] = {'over': e.over, 'of': e.of, 'where': rules(e.where),
                         'order': list(e.order), 'order_on': e.order_on}
    return out


def _as_report(body: Dict) -> Report:
    def rules(items):
        return tuple(Narrow(**one) for one in (items or []))

    attach = body.get('attach')
    expand = body.get('expand')
    return Report(
        name=str(body.get('name') or 'Untitled'),
        spine=str(body.get('spine') or 'risers'),
        columns=tuple(body.get('columns') or ()),
        keep_all=bool(body.get('keep_all', True)),
        where=rules(body.get('where')),
        attach=Attach(source=attach['source'], on=attach.get('on', ''),
                      to=attach.get('to', 'id'),
                      where=rules(attach.get('where')),
                      reduce=attach.get('reduce', 'latest'),
                      by=attach.get('by', '')) if attach else None,
        expand=Expand(over=expand['over'], of=expand.get('of', ''),
                      where=rules(expand.get('where')),
                      order=tuple(expand.get('order') or ()),
                      order_on=expand.get('order_on', '')) if expand else None,
    )


def _path():
    return settings.DATA_DIR / _FILE


def mine() -> List[Report]:
    """
    Every report, the ones that ship first and then the ones somebody made.

    A saved one taking a built-in's name replaces it, so a preset can be
    adjusted and kept rather than copied under a second name and the pair
    left to drift.
    """
    out = {report.name: report for report in BUILT_IN}
    for body in _read():
        try:
            made = _as_report(body)
        except Exception as exc:
            logger.warning(f'could not read a saved report: {exc}')
            continue
        out[made.name] = made
    return list(out.values())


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


def keep(report: Report) -> None:
    """Save one, replacing any of the same name."""
    with _lock:
        held = [b for b in _read() if b.get('name') != report.name]
        held.append(_as_dict(report))
        _write(held)
    logger.info(f'report {report.name!r} saved')


def drop(name: str) -> None:
    """
    Forget one.

    A built-in comes back, because it is in the code rather than the file.
    That is the honest behaviour: deleting it removes the changes somebody
    made to it, not the report itself.
    """
    with _lock:
        _write([b for b in _read() if b.get('name') != name])
    logger.info(f'report {name!r} dropped')


def is_built_in(name: str) -> bool:
    return any(report.name == name for report in BUILT_IN)


def _write(bodies: List[Dict]) -> None:
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'reports': bodies}, indent=2,
                                   default=str), encoding='utf-8')
    except Exception as exc:
        logger.error(f'could not write {path}: {exc}')
        raise
