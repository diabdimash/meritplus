"""
What each control on the Report Builder does to a report.

A choice made on the page -- link a record, reduce it another way, split
the rows, add a condition, move a column -- is a function from the report
as it was to the report as it is now. Nothing here draws or saves; the
page draws the controls and keeps what these return.
"""

from dataclasses import replace
from typing import Optional, Sequence

from domain import reporting
from domain.report_fields import FIELDS, LINE_ORDER
from domain.reporting import Attach, Expand, Narrow, Report
from features.reports import gather, rules
from features.reports.rules import ON_PARTS, ON_ROWS, on_link


#: The columns a new report starts with, by what a row is.
STARTING_COLUMNS = {
    'risers': ('risers.site_name', 'risers.joint_number',
               'risers.serial_number', 'risers.state'),
    'assessments': ('risers.site_name', 'risers.joint_number',
                    'assessments.assessed_date', 'assessments.assessor',
                    'assessments.inspection_type',
                    'assessments.status_name'),
    'inspections': ('risers.site_name', 'risers.joint_number',
                    'inspections.date', 'inspections.type',
                    'inspections.status', 'inspections.created_by'),
    'operations': ('operations.rig_name', 'operations.well_name',
                   'operations.latched', 'operations.unlatched',
                   'operations.days'),
    'library': ('library.rig', 'library.title', 'library.type_name',
                'library.number', 'library.issued', 'library.expires'),
    'bolts': ('bolts.rig', 'bolts.serial_number', 'bolts.kind',
              'bolts.state', 'bolts.condition', 'bolts.next_inspection',
              'bolts.next_inspection_type'),
    'bolt_inspections': ('bolt_inspections.rig',
                         'bolt_inspections.serial_number',
                         'bolt_inspections.kind', 'bolt_inspections.date',
                         'bolt_inspections.type',
                         'bolt_inspections.status'),
}

#: The columns that come with linking something, so a link shows up in the
#: spreadsheet the moment it is made.
LINKED_COLUMNS = {
    'assessments': ('assessments.assessed_date', 'assessments.status_name'),
    'inspections': ('inspections.date', 'inspections.type'),
    'certificates': ('certificates.number', 'certificates.expires'),
    'operations': ('operations.well_name', 'operations.latched'),
    'bolt_inspections': ('bolt_inspections.date', 'bolt_inspections.type'),
    'daily_reports': ('daily_reports.day', 'daily_reports.max_wave_height',
                      'daily_reports.max_riser_angle'),
}

SPLIT_COLUMNS = {
    'anomalies': ('lines.part', 'lines.remaining_life'),
    'recorded_anomalies': ('lines.part', 'lines.severity'),
    'welds': ('welds.name', 'welds.life'),
    'parts': ('parts.end', 'parts.name', 'parts.grade_number',
              'parts.notes'),
}


def moved(columns: Sequence[str], key: str, step: int) -> tuple:
    """The columns with one moved a place left (-1) or right (+1)."""
    out = list(columns)
    if key not in out:
        return tuple(out)
    at = out.index(key)
    to = at + step
    if 0 <= to < len(out):
        out[at], out[to] = out[to], out[at]
    return tuple(out)


def placed(columns: Sequence[str], key: str, to: str, after: bool) -> tuple:
    """The columns with `key` dropped before or after `to`."""
    out = [k for k in columns if k != key]
    if key not in columns or to not in out:
        return tuple(columns)
    at = out.index(to) + (1 if after else 0)
    out.insert(at, key)
    return tuple(out)


def starting(spine: str, name: str) -> Report:
    """A new report of somebody's own, ready to run as it stands."""
    return Report(name=name, spine=spine,
                  columns=STARTING_COLUMNS.get(spine, ()))


def add_columns(columns: Sequence[str], extra: Sequence[str]) -> tuple:
    return tuple(columns) + tuple(k for k in extra if k not in columns)


def _new_link(source: str, reduce: str = 'latest') -> Attach:
    return Attach(source, on=gather.JOINS.get(source, 'riser_id'),
                  to=gather.LINK_TO.get(source, 'id'),
                  by=gather.NEWEST_BY.get(source, ''), reduce=reduce)


def linked(report: Report, source: str) -> Report:
    """The report with `source` linked to its rows, and its columns added."""
    if report.link(source) is not None:
        return report
    return replace(report.with_link(_new_link(source)),
                   columns=add_columns(report.columns,
                                       LINKED_COLUMNS.get(source, ())))


def unlinked(report: Report, source: str) -> Report:
    """
    The report without its link to `source`.

    Its columns and conditions stay, and are flagged: removing them
    unasked is how a careful set of twelve columns becomes four without
    anybody noticing which went.
    """
    return report.without_link(source)


def relinked(report: Report, old: str, new: str) -> Report:
    """The link to `old` swapped for one to `new`, in the same place."""
    link = report.link(old)
    if link is None or old == new or report.link(new) is not None:
        return report
    made = _new_link(new, link.reduce)
    return replace(report,
                   links=tuple(made if one.source == old else one
                               for one in report.links),
                   columns=add_columns(report.columns,
                                       LINKED_COLUMNS.get(new, ())))


def reduced(report: Report, source: str, how: str) -> Report:
    """One link's records reduced another way."""
    link = report.link(source)
    if link is None or link.reduce == how:
        return report
    extra = {'exists': (f'{source}.found',), 'count': (f'{source}.count',)}
    return replace(report.with_link(replace(link, reduce=how)),
                   columns=add_columns(report.columns,
                                       extra.get(how, ())))


def per_parted(report: Report, source: str, on: bool) -> Report:
    """
    The link taking each part from its own record, or all from one.

    Turned on, Assessed Date is added if it is not a column: each line may
    then come from a different assessment, and without the date nobody can
    see which, or check it.
    """
    link = report.link(source)
    if link is None or link.per_part == on:
        return report
    made = report.with_link(replace(link, per_part=on))
    if on and source == 'assessments':
        made = replace(made, columns=add_columns(
            made.columns, ('assessments.assessed_date',)))
    return made


def required(report: Report, source: str, on: bool) -> Report:
    link = report.link(source)
    if link is None:
        return report
    return report.with_link(replace(link, required=on))


def split(report: Report, over: str) -> Report:
    """The report with its rows split over `over`, or not split ('')."""
    if not over:
        return replace(report, expand=None)
    if report.expand and report.expand.over == over:
        return report
    if over == 'anomalies':
        # Every line, blank or not: a line nothing was recorded on is part
        # of the answer, and filtering it out unasked hid the hydraulic
        # lines and every joint never given a remaining life.
        made = Expand(over=over, order=LINE_ORDER, order_on='part')
    elif over == 'recorded_anomalies':
        made = Expand(over=over, order=LINE_ORDER, order_on='part')
    elif over == 'welds':
        made = Expand(over=over, order=('A', 'B', 'C'), order_on='name')
    else:
        made = Expand(over=over)
    return replace(report, expand=made,
                   columns=add_columns(report.columns,
                                       SPLIT_COLUMNS.get(over, ())))


def conditions_in(report: Report, place: str) -> tuple:
    if place == ON_ROWS:
        return report.where
    if place == ON_PARTS:
        return report.expand.where if report.expand else ()
    link = report.link(rules.linked_source(place))
    return link.where if link else ()


def _with_conditions(report: Report, place: str, items: tuple) -> Report:
    if place == ON_ROWS:
        return replace(report, where=items)
    if place == ON_PARTS:
        if report.expand:
            return replace(report, expand=replace(report.expand, where=items))
        return report
    link = report.link(rules.linked_source(place))
    if link is None:
        return report
    return report.with_link(replace(link, where=items))


def with_rule(report: Report, place: str, at: Optional[int],
              rule: Narrow) -> Report:
    """The report with a condition added (at None) or one replaced."""
    items = list(conditions_in(report, place))
    if at is None or not 0 <= at < len(items):
        items.append(rule)
    else:
        items[at] = rule
    return _with_conditions(report, place, tuple(items))


def without_rule(report: Report, place: str, at: int) -> Report:
    items = tuple(r for i, r in enumerate(conditions_in(report, place))
                  if i != at)
    return _with_conditions(report, place, items)


def place_of_column(report: Report, key: str) -> Optional[str]:
    """Where a condition on this column would go, or None if it cannot."""
    found = FIELDS.get(key)
    if found is None or not found.path:
        return None
    reach = reporting.reach(report, found.source)
    if reach in ('spine', 'spine.riser'):
        return ON_ROWS
    if reach == 'part':
        return ON_PARTS
    if reach and reach.startswith('link.'):
        return on_link(found.source)
    return None
