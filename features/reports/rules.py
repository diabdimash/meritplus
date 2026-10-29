"""
What each choice in the builder allows, given the choices before it.

A report is built a step at a time -- what a row is, what is linked to
it, which of those, how a row splits, which columns -- and every step
narrows what the next can be. Lines are on an assessment, so "split into
each line" means nothing until an assessment is linked. "Whether there is any"
keeps no record, so there is nothing to split and no assessor to show. An
inspection type is MAJOR, ANNUAL or ADHOC and nothing else.

The first builder hid what did not fit. A hidden option is one nobody can
ask about: somebody looking for the split, not finding it, and not knowing
it needs an assessment attached first, has learned nothing. So here every
option is returned, and the ones that do not fit come back disabled with
the reason in a sentence -- which the page shows beside the greyed-out
option rather than leaving the person to guess.

The other direction matters as much. A change upstream can make something
already chosen stop meaning anything -- attach inspections instead of
assessments and the Assessor column has nowhere to come from. That column
is not silently dropped: `column_problems` and `condition_problems` flag
it, `run_blockers` will not let the report run with it, and the page says
which and why.

Everything enumerable comes from Merit's catalogues (domain/catalogs.json)
or, for the lines of a riser, from the list the domain already keeps.
Nothing a person picks from is typed in.

No drawing here and no network: these are the builder's decisions, and
they are tested without a browser.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from domain import catalog, reporting
from domain.report_fields import (ANY_LINE, ANY_PART, ANY_WELD, FIELDS,
                                  SOURCE_TITLES, by_path, of_source)
from domain.reporting import (CHOICE, DATE, FLAG, NUMBER, TEXT, THIS_YEAR,
                              Field, Narrow, Report)
from features.reports import gather


@dataclass(frozen=True)
class Option:
    """One thing that can be chosen, and whether it can be now."""

    value: str
    label: str
    enabled: bool = True
    #: Why not, in a sentence, when it cannot be.
    why: str = ''
    #: What choosing it gives, said under the label.
    hint: str = ''


def _off(option: Option, why: str) -> Option:
    return Option(option.value, option.label, False, why, option.hint)


# ------------------------------------------------------------- what a row is

SPINES: Tuple[Option, ...] = (
    Option('risers', 'riser',
           hint='Every joint on the rigs, including ones with nothing '
                'attached — the gaps are what you are looking for'),
    Option('assessments', 'assessment',
           hint='Every assessment made on the rigs. A joint assessed twice '
                'is two rows'),
    Option('inspections', 'inspection',
           hint='Every inspection recorded: when, what type, by whom'),
    Option('operations', 'well',
           hint='Every well the rigs drilled, latched to unlatched'),
    Option('library', 'library document',
           hint='Every certificate, data book and disposition in the '
                'library, by rig'),
    Option('bolts', 'bolt or insert',
           hint='Every bolt and insert on the rigs: state, condition, next '
                'inspection'),
    Option('bolt_inspections', 'bolt or insert inspection',
           hint='Every inspection of a bolt or an insert'),
)

#: For the start screen: what each kind of row is good for.
EXAMPLES = {
    'risers': 'Which joints have not had a major inspection this year',
    'assessments': 'Every major assessment in 2026, with its assessor',
    'inspections': 'Every pending inspection, oldest first',
    'operations': 'Days on each well, and the water depth',
    'library': 'Every certificate that expires in the next 90 days',
    'bolts': 'Inserts due a major inspection, and when they were last seen',
    'bolt_inspections': 'Every bolt inspection still pending',
}

ROW_WORD = {'risers': 'riser', 'assessments': 'assessment',
            'inspections': 'inspection', 'operations': 'well',
            'library': 'document', 'bolts': 'bolt or insert',
            'bolt_inspections': 'bolt inspection'}


def spine_options() -> List[Option]:
    return list(SPINES)


# ------------------------------------------------------ what hangs off it

_LINKS = (
    Option('assessments', 'assessment',
           hint='What was decided about the joint, and when'),
    Option('inspections', 'inspection',
           hint='The record of a visit: when, what type, by whom'),
    Option('certificates', 'certificate',
           hint='The document Merit holds against the joint as current, '
                'from its library. One read per riser'),
    Option('operations', 'well',
           hint="The wells drilled by the riser's rig"),
    Option('bolt_inspections', 'inspection',
           hint='Its inspections: when, what type, by whom'),
    Option('daily_reports', 'daily reading',
           hint='Weather, currents and riser angle, a row a day'),
)

THING = {'assessments': 'assessment', 'inspections': 'inspection',
         'daily_reports': 'daily reading', 'certificates': 'certificate',
         'operations': 'well', 'bolt_inspections': 'inspection'}

#: What each kind of row can have linked to it. A riser is what the other
#: records are about; a bolt carries its own inspections; a well its days.
LINKABLE = {
    'risers': ('assessments', 'inspections', 'certificates', 'operations'),
    'bolts': ('bolt_inspections',),
    'operations': ('daily_reports',),
}

#: Linked records Merit holds no more than one of for a row.
ONLY_ONE = ('certificates',)


def on_link(source: str) -> str:
    """The place a condition on a linked collection sits."""
    return f'link.{source}'


def _not_here(report: Report) -> str:
    """Why nothing can be linked to these rows."""
    row = ROW_WORD.get(report.spine, report.spine)
    if report.spine in ('assessments', 'inspections'):
        return (f"Each {row} is already about one riser, and its riser's "
                f"columns can be added directly.")
    if report.spine == 'library':
        return ("Merit's library search does not say which joint a "
                "document is for. Start from risers and link the "
                "certificate.")
    if report.spine == 'bolt_inspections':
        return ('Each inspection is already about one bolt or insert, and '
                'its serial number and kind can be added directly.')
    return f'Nothing is linked to a {row}.'


def link_options(report: Report, current: str = '') -> List[Option]:
    """
    What can be linked to this report's rows -- as a new link, or in place
    of `current`.

    A riser can carry its assessments, its inspections, its certificate and
    its rig's wells, one link of each. A bolt or insert carries its
    inspections. An assessment or an inspection is already about one riser
    -- that riser's columns are offered directly -- so nothing hangs off
    it. A well's daily readings exist in Merit but are read one well at a
    time, and nothing here reads them for a whole rig yet.
    """
    allowed = LINKABLE.get(report.spine)
    if not allowed:
        why = _not_here(report)
        return [_off(option, why) for option in _LINKS
                if option.value in ('assessments', 'inspections')]
    out = []
    for option in _LINKS:
        if option.value not in allowed:
            continue
        if option.value != current and report.link(option.value):
            out.append(_off(option, f'Already linked. A row carries one '
                                    f'{THING[option.value]}, or a count of '
                                    f'them.'))
        else:
            out.append(option)
    return out


def can_link_more(report: Report) -> bool:
    return any(o.enabled for o in link_options(report))


def part_words(report: Report) -> Tuple[str, str]:
    """What the rows are split into, one and many: line/lines, weld/welds."""
    over = report.expand.over if report.expand else 'anomalies'
    return {'welds': ('weld', 'welds'),
            'parts': ('part', 'parts')}.get(over, ('line', 'lines'))


def _why_not_per_part(report: Report, link) -> str:
    """
    Why the parts of a row cannot each come from their own record, or ''.

    The rows have to be split into parts, from this record; and it picks
    one record per part, so the link has to be the latest or the first.
    The conditions on parts have to be on the parts the rows are split into.
    """
    over = report.expand.over if report.expand else ''
    thing = THING.get(link.source, 'record')
    if over not in reporting.PART_LISTS:
        into = 'each part' if link.source == 'inspections' else 'lines'
        return (f'The rows are not split into parts of the {thing}: split '
                f'them into {into} first.')
    if report.expand.carried_by(report) != f'link.{link.source}':
        return f'The rows are not split from the {thing}\'s parts.'
    if link.reduce not in ('latest', 'first'):
        return (f'Each part from its own {thing} picks one {thing} per '
                f'part: choose the latest or the first, not every or a '
                f'count.')
    split = over if over in ('welds', 'parts') else 'anomalies'
    for rule in link.where:
        head = rule.field.split('.')[0]
        head = 'anomalies' if head == 'recorded_anomalies' else head
        if head in reporting.PART_LISTS and head != split:
            one, many = part_words(report)
            return (f'A condition is on the wrong parts: the rows are '
                    f'{many}.')
    return ''


def per_part_options(report: Report, link) -> List[Option]:
    """
    Where a row's parts come from: all from one record, or each from its
    own. Said in full, because they give different answers where a part
    was re-measured on its own.
    """
    one, many = part_words(report)
    thing = THING.get(link.source, 'record')
    newest = 'oldest' if link.reduce == 'first' else 'newest'
    whole = Option(
        'one', f'all {many} from one {thing}',
        hint=f'The {newest} {thing} that meets the conditions — a '
             f'condition on a {one} meaning any of its {many} — and every '
             f'{one} of the joint read from it, with one date.')
    own = Option(
        'own', f'each {one} from its own {thing}',
        hint=f'For every {one}, the {newest} {thing} in which that {one} '
             f'meets the conditions on {many}. {many.capitalize()} can come '
             f'from different {thing}s — a {one} re-measured on its own is '
             f'read from the re-measurement, the rest from the one before.')
    why = _why_not_per_part(report, replace(link, per_part=True))
    return [whole, _off(own, why) if why else own]


def link_problem(report: Report, link) -> str:
    """Why a link no longer fits, or '' when it does."""
    allowed = LINKABLE.get(report.spine, ())
    if link.source not in allowed:
        return _not_here(report) if not allowed else \
            f'A {ROW_WORD.get(report.spine, "row")} has no ' \
            f'{THING.get(link.source, link.source)}s to link.'
    if link.source in ONLY_ONE and link.reduce in ('first', 'all'):
        return 'Merit holds one current certificate against a joint.'
    if link.per_part:
        why = _why_not_per_part(report, link)
        if why:
            return why
    return _multiplied_by(report, link.source) if link.multiplies else ''


# ------------------------------------------------------------ which of them

def _multiplier(report: Report, leaving_out: str) -> str:
    """
    The source already giving a row more than one row, other than
    `leaving_out`, or ''.

    A row may repeat for one thing: every inspection, or every assessment
    and its lines. Two at once is a row per pair -- three inspections and
    four lines make twelve rows that mean nothing.
    """
    for link in report.links:
        if link.source != leaving_out and link.multiplies:
            return link.source
    if report.expand:
        carrier = reporting.SPLITS_FROM.get(report.expand.over, '')
        if carrier and carrier != leaving_out and carrier != report.spine:
            return carrier
    return ''


def _multiplied_by(report: Report, source: str) -> str:
    other = _multiplier(report, source)
    if not other:
        return ''
    if report.expand and reporting.SPLITS_FROM.get(report.expand.over) \
            == other and not (report.link(other)
                              and report.link(other).multiplies):
        said = wording_split(report.expand.over)
        return (f'Rows already split into {said}. A row for every '
                f'{THING.get(source, source)} as well would pair each '
                f'with each.')
    return (f'Rows already repeat for every {THING.get(other, other)}. A '
            f'row for every {THING.get(source, source)} as well would pair '
            f'each with each.')


def wording_split(over: str) -> str:
    return {'anomalies': 'lines', 'recorded_anomalies': 'lines',
            'welds': 'welds', 'daily_reports': 'days'}.get(over, over)


#: What each linked collection is newest by, as the menus say it.
BY = {'assessments': 'assessed date', 'inspections': 'inspection date',
      'daily_reports': 'date',
      'certificates': 'issue date', 'operations': 'latch date',
      'bolt_inspections': 'inspection date'}


def reduce_options(report: Report, source: str = 'assessments'
                   ) -> List[Option]:
    """How many of a linked collection a row keeps, and what that gives."""
    thing = THING.get(source, 'record')
    row = ROW_WORD.get(report.spine, report.spine)
    by = BY.get(source, 'date')
    latest = Option('latest', 'the latest',
                    hint=f'The newest {thing} by {by}. One row a {row}.')
    first = Option('first', 'the first',
                   hint=f'The oldest {thing} by {by}. One row a {row}.')
    every = Option('all', 'every',
                   hint=f'A row for each {thing}: a {row} with three gives '
                        f'three rows.')
    if source in ONLY_ONE:
        latest = Option('latest', 'the current',
                        hint=f'The {thing} Merit holds against the {row}.')
        why = f'Merit holds one current {thing} against a {row}.'
        first, every = _off(first, why), _off(every, why)
    else:
        why = _multiplied_by(report, source)
        if why:
            every = _off(every, why)
    found = [o for o in FIELDS.values() if o.source == source and o.counts]
    named = {o.counts: o.title for o in found}
    options = [latest]
    options += [
        first, every,
        Option('exists', 'whether there is any',
               hint=f'Yes or no, in the {named.get("exists", "Found")} column. '
                    f'Keeps no {thing} to show or split.'),
    ]
    if 'count' in named:
        options.append(Option(
            'count', 'how many',
            hint=f'A number, in the {named["count"]} column. Keeps no {thing} '
                 f'to show or split.'))
    return options


# --------------------------------------------------------- how a row splits

_SPLITS = (
    Option('anomalies', 'each line',
           hint='Six rows a joint, main tube first: Main Tube, Choke '
                'Line, Kill Line, Mud Boost and the two hydraulic lines — '
                'blank where nothing was recorded'),
    Option('recorded_anomalies', 'each line with an anomaly',
           hint='Only the lines something was found on'),
    Option('welds', 'each weld',
           hint='Three rows a joint: welds A, B and C'),
    Option('parts', 'each part',
           hint='A row for every part the inspection recorded — Box end › '
                'Riser Hardware, Box end › Choke Line, Pin end › Kill Line '
                '… — with its grade, notes, repair and every reading on it'),
)

#: Which splits come from which record.
SPLIT_FROM = {'anomalies': 'assessments', 'recorded_anomalies': 'assessments',
              'welds': 'assessments', 'parts': 'inspections'}


def _why_no_lines(report: Report) -> str:
    """Why this report holds no assessment to split, or ''."""
    if not gather._holder(report):
        if report.spine == 'inspections':
            return 'Lines and welds are recorded on an assessment, not an ' \
                   'inspection. Start from assessments instead.'
        if report.spine != 'risers':
            return 'Lines and welds are on an assessment.'
        link = report.link('assessments')
        if link is None:
            return 'Lines and welds are on an assessment. Link one first.'
        said = {'exists': 'whether there is any', 'count': 'how many'}.get(
            link.reduce, link.reduce)
        return (f'"{said}" keeps no assessment to split. Choose the latest, '
                f'the first or every.')
    other = _multiplier(report, 'assessments')
    if other:
        return (f'Rows already repeat for every {THING.get(other, other)}. '
                f'Splitting into lines as well would pair each line with '
                f'each {THING.get(other, other)}.')
    return ''


def _why_no_parts(report: Report) -> str:
    """Why this report holds no inspection to split into its parts, or ''."""
    if not gather._holder(report, 'inspections'):
        if report.spine == 'assessments':
            return 'Parts are recorded on an inspection, not an ' \
                   'assessment. Start from inspections instead.'
        if report.spine != 'risers':
            return 'Parts are on an inspection.'
        link = report.link('inspections')
        if link is None:
            return 'Parts are on an inspection. Link one first.'
        said = {'exists': 'whether there is any', 'count': 'how many'}.get(
            link.reduce, link.reduce)
        return (f'"{said}" keeps no inspection to split. Choose the latest, '
                f'the first or every.')
    other = _multiplier(report, 'inspections')
    if other:
        return (f'Rows already repeat for every {THING.get(other, other)}. '
                f'Splitting into parts as well would pair each part with '
                f'each {THING.get(other, other)}.')
    return ''


def split_options(report: Report) -> List[Option]:
    """
    How the rows can split, each greyed with the reason where the report
    holds nothing to split it from. Lines, welds and parts are a riser's,
    so they are not offered at all on documents, bolts and wells, where
    there is no way to reach them.
    """
    if report.spine not in ('risers', 'assessments', 'inspections'):
        return []
    out = []
    for option in _SPLITS:
        why = _why_no_parts(report) if option.value == 'parts' \
            else _why_no_lines(report)
        out.append(_off(option, why) if why else option)
    return out


def can_split(report: Report) -> bool:
    return any(o.enabled for o in split_options(report))


def split_problem(report: Report) -> str:
    """Why the chosen split no longer means anything, or ''."""
    if not report.expand:
        return ''
    for option in split_options(report):
        if option.value == report.expand.over:
            return option.why
    return 'These rows have nothing to split.'


# ----------------------------------------------------------------- columns

def _unreached(report: Report, source: str) -> str:
    """Why fields read off `source` cannot fill a column of this report."""
    what = SOURCE_TITLES.get(source, source).lower()
    row = ROW_WORD.get(report.spine, report.spine)
    if source == 'parts':
        return _why_no_parts(report) or \
            'Split the rows into each part of the inspection first: a ' \
            'column per part needs a row per part.'
    if source in ('lines', 'welds'):
        return _why_no_lines(report) or \
            f'Split into each {what} first: a column per {what} needs a ' \
            f'row per {what}.'
    link = report.link(source)
    if link is not None and not link.keeps_record:
        said = {'exists': 'whether there is any', 'count': 'how many'}.get(
            link.reduce, link.reduce)
        return f'"{said}" keeps no {what} to read this from.'
    if source in LINKABLE.get(report.spine, ()):
        thing = THING.get(source, what)
        return f'Link {"an" if thing[0] in "aeiou" else "a"} {thing} first.'
    if report.spine == 'operations':
        return f'A well is not about one {what}.'
    return f'Each {row} is not about one {what}.'


#: Which sources each kind of report shows in the column chooser, in order.
#: The ones that cannot be reached are still shown, greyed, with the reason.
_SHOWN = {
    'risers': ('risers', 'assessments', 'inspections', 'certificates',
               'operations', 'lines', 'welds', 'parts'),
    'assessments': ('assessments', 'risers', 'lines', 'welds'),
    'inspections': ('inspections', 'parts', 'risers'),
    'operations': ('operations', 'daily_reports'),
    'library': ('library',),
    'bolts': ('bolts', 'bolt_inspections'),
    'bolt_inspections': ('bolt_inspections',),
}


def field_state(report: Report, key: str) -> Option:
    """Whether a column can be filled in this report, and what it costs."""
    found = FIELDS.get(key)
    if found is None:
        return Option(key, key, False, 'No longer a field Merit Plus reads.')
    hint = 'Slower: one read from Merit per assessment' if found.costly else ''
    option = Option(key, found.title, hint=hint)
    if found.counts:
        if report.link(found.source) is None:
            thing = THING.get(found.source, found.source)
            return _off(option, f'Counts the linked {thing}s, and none are '
                                f'linked.')
        return option
    place = reporting.reach(report, found.source)
    if found.source == 'days' or place is None:
        return _off(option, _unreached(report, found.source))
    # A part's column is reached through the split, so a split stranded by
    # a change above it strands these with it, for the same reason.
    if place == 'part' and split_problem(report):
        return _off(option, split_problem(report))
    if place.startswith('link.'):
        link = report.link(found.source)
        why = link_problem(report, link)
        if why:
            return _off(option, why)
    return option


@dataclass(frozen=True)
class Group:
    """A heading in the column chooser and the fields under it."""

    source: str
    title: str
    fields: Tuple[Option, ...]
    enabled: bool = True
    why: str = ''


def column_groups(report: Report) -> List[Group]:
    """
    The column chooser, grouped by where each field comes from.

    A whole group that cannot be reached is shown once, greyed, with its
    reason at the head -- twenty greyed fields each saying "link an
    assessment first" is noise, and one heading saying it is not. A linked
    collection's counts come first in its group, because with "whether
    there is any" they are the only columns it has.
    """
    out = []
    for source in _SHOWN.get(report.spine, ()):
        fields = of_source(source, counted=True) + of_source(source)
        options = tuple(field_state(report, one.key) for one in fields)
        reached = any(o.enabled for o in options)
        why = '' if reached else (options[-1].why if options else '')
        out.append(Group(source, SOURCE_TITLES.get(source, source), options,
                         enabled=reached, why=why))
    return out


def column_problems(report: Report) -> Dict[str, str]:
    """The chosen columns that cannot be filled now, and why."""
    out = {}
    for key in report.columns:
        state = field_state(report, key)
        if not state.enabled:
            out[key] = state.why
    return out


# -------------------------------------------------------------- conditions

#: Where a condition sits: on the rows themselves, on a linked collection
#: before it is reduced (`on_link(source)`), or on the parts a row is split
#: over.
ON_ROWS, ON_PARTS = 'rows', 'parts'


@dataclass(frozen=True)
class Choosable:
    """A field a condition can be on, as the condition will name it."""

    field: Field
    #: The attribute path from the record the condition is checked against.
    path: str
    option: Option


def linked_source(place: str) -> str:
    return place[len('link.'):] if place.startswith('link.') else ''


def condition_fields(report: Report, place: str) -> List[Choosable]:
    """
    What a condition in `place` can be on.

    On a linked record a condition may be on anything, the detail
    included: the run reads the candidates whole, newest first, until one
    passes -- "the latest assessment where a line has a remaining life".
    An assessment's lines can be asked about as "a line's ...".

    On the rows themselves a costly field is shown and disabled: the rows
    are what the run is about, and reading every one whole to choose them
    would be the whole rig's history, a read each.
    """
    out: List[Choosable] = []

    def add(field: Field, path: str, slow_matters: bool, why: str = ''):
        if not field.path:
            return
        option = Option(field.key, field.title)
        if why:
            option = _off(option, why)
        elif slow_matters and field.costly:
            option = _off(option, 'Only on the detail, which is read after '
                                  'the rows are chosen. Add it as a column '
                                  'instead.')
        out.append(Choosable(field, path, option))

    source = linked_source(place)
    if place == ON_ROWS:
        for field in of_source(report.spine):
            add(field, field.path, True)
        if report.spine in reporting.HOLDS_RISER:
            for field in of_source('risers'):
                add(field, f'riser.{field.path}', True)
    elif source and report.link(source):
        for field in of_source(source):
            add(field, field.path, False)
        if source == 'assessments':
            for field in ANY_LINE + ANY_WELD:
                add(field, field.path, False)
        if source == 'inspections':
            for field in ANY_PART:
                add(field, field.path, False)
    elif place == ON_PARTS and report.expand:
        part = reporting.PART_SOURCE.get(report.expand.over, '')
        stranded = split_problem(report)
        for field in of_source(part):
            add(field, field.path, False, stranded)
    return out


def field_for(report: Report, place: str, path: str) -> Optional[Field]:
    """The field a condition already in the report is on."""
    for one in condition_fields(report, place):
        if one.path == path:
            return one.field
    return None


def places(report: Report) -> List[Tuple[str, tuple]]:
    """Every place a condition can sit in this report, with what is there."""
    out = [(ON_ROWS, report.where)]
    out += [(on_link(link.source), link.where) for link in report.links]
    if report.expand:
        out.append((ON_PARTS, report.expand.where))
    return out


def condition_problems(report: Report) -> Dict[Tuple[str, int], str]:
    """
    Conditions that no longer mean anything, keyed (place, position).

    A condition on an assessment's status, left behind after switching to
    inspections, would quietly match nothing -- or, because an inspection
    has a status too, quietly match something else.
    """
    out = {}
    for place, items in places(report):
        offered = {c.path: c for c in condition_fields(report, place)}
        for at, rule in enumerate(items):
            found = offered.get(rule.field)
            if found is None:
                out[(place, at)] = 'This condition is on something these ' \
                                   'records do not have.'
            elif not found.option.enabled:
                out[(place, at)] = found.option.why
    return out


# ------------------------------------------- what a condition can say

#: How a condition reads, by the kind of field it is on. The value is the
#: word in the condition's middle button.
OPERATORS = {
    CHOICE: (('is', 'is'), ('is_not', 'is not'), ('empty', 'is blank'),
             ('present', 'is not blank')),
    DATE: (('this_year', 'is this year'), ('last', 'is in the last'),
           ('year', 'is in the year'), ('between', 'is between'),
           ('after', 'is on or after'), ('before', 'is on or before'),
           ('empty', 'is blank'), ('present', 'is not blank')),
    NUMBER: (('at_least', 'is at least'), ('at_most', 'is at most'),
             ('between', 'is between'), ('empty', 'is blank'),
             ('present', 'is not blank')),
    TEXT: (('contains', 'contains'), ('is', 'is'), ('is_not', 'is not'),
           ('empty', 'is blank'), ('present', 'is not blank')),
    FLAG: (('yes', 'is yes'), ('no', 'is no')),
}

#: The spans "is in the last" offers, in days.
SPANS = ((30, 'last 30 days'), (90, 'last 90 days'),
         (182, 'last 6 months'), (365, 'last 12 months'),
         (730, 'last 2 years'))


def operator_options(field: Field) -> List[Option]:
    return [Option(value, label)
            for value, label in OPERATORS.get(field.kind, OPERATORS[TEXT])]


def values_for(field: Field, report: Optional[Report] = None) -> List[Option]:
    """
    The values a CHOICE can take, from Merit's own list.

    Labelled as a person writes them -- Major, Ad hoc -- and valued as Merit
    spells them, so the condition compares against what Merit sends.

    A riser's scrapped and not-in-programme states are only on the rows
    when the report reads the whole fleet, so on a report that does not,
    those two are offered disabled with the reason: picking one would find
    nothing and look like an answer.
    """
    if field.choices:
        names = list(field.choices)
    elif field.catalog:
        names = list(catalog.catalogs().get(field.catalog, {}).values())
    else:
        return []
    out = []
    seen = set()
    for name in names:
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        option = Option(name, _label(field, name))
        if report is not None and field.catalog == 'RiserStates' \
                and field.source == 'risers' and report.spine == 'risers' \
                and not report.whole_fleet \
                and name.casefold() in GONE_STATES:
            option = _off(option, 'Only on the rows when scrapped and '
                                  'not-in-programme joints are included.')
        out.append(option)
    return out


#: The riser states Merit's own search leaves out.
GONE_STATES = ('scrapped', 'not in program')


def _label(field: Field, name: str) -> str:
    if field.catalog == 'Conditions':
        return name
    return reporting.pretty(name)


def years(now: Optional[datetime] = None, back: int = 12) -> List[int]:
    """The years a date condition offers, newest first."""
    year = (now or datetime.now()).year
    return list(range(year, year - back, -1))


def rule_for(path: str, operator: str, *, values: Sequence[str] = (),
             text: str = '', low: Optional[float] = None,
             high: Optional[float] = None, year: Optional[int] = None,
             days: Optional[int] = None,
             start: Optional[datetime] = None,
             end: Optional[datetime] = None) -> Narrow:
    """
    A condition from what the condition editor holds.

    Raises ValueError with something to tell the person when what is held
    does not make a condition -- no value ticked, a range the wrong way
    round -- rather than making one that matches nothing.
    """
    if operator in ('is', 'is_not'):
        picked = tuple(v for v in values if str(v).strip()) or \
            ((text.strip(),) if text.strip() else ())
        if not picked:
            raise ValueError('Choose at least one value.')
        return Narrow(path, among=picked, negate=operator == 'is_not')
    if operator == 'empty':
        return Narrow(path, present=False)
    if operator == 'present':
        return Narrow(path, present=True)
    if operator == 'yes':
        return Narrow(path, equals=True)
    if operator == 'no':
        return Narrow(path, equals=False)
    if operator == 'contains':
        if not text.strip():
            raise ValueError('Type what it should contain.')
        return Narrow(path, contains=text.strip())
    if operator == 'at_least':
        if low is None:
            raise ValueError('Give a number.')
        return Narrow(path, at_least=low)
    if operator == 'at_most':
        if high is None:
            raise ValueError('Give a number.')
        return Narrow(path, at_most=high)
    if operator == 'between' and (low is not None or high is not None):
        if low is None or high is None:
            raise ValueError('Give both ends of the range.')
        if low > high:
            raise ValueError('The first number is bigger than the second.')
        return Narrow(path, at_least=low, at_most=high)
    if operator == 'this_year':
        return Narrow(path, year=THIS_YEAR)
    if operator == 'year':
        if not year:
            raise ValueError('Choose a year.')
        return Narrow(path, year=int(year))
    if operator == 'last':
        if not days:
            raise ValueError('Choose how far back.')
        return Narrow(path, within_days=int(days))
    if operator in ('between', 'after', 'before'):
        if operator in ('between', 'after') and start is None:
            raise ValueError('Choose a date.')
        if operator in ('between', 'before') and end is None:
            raise ValueError('Choose a date.')
        if start and end and start > end:
            raise ValueError('The first date is after the second.')
        # "On or before 3 March" includes all of 3 March.
        until = end.replace(hour=23, minute=59, second=59) if end else None
        return Narrow(path, after=start if operator != 'before' else None,
                      before=until if operator != 'after' else None)
    raise ValueError(f'Nothing reads {operator!r}.')


def operator_of(rule: Narrow, field: Optional[Field] = None) -> str:
    """Which operator an existing condition was made with."""
    if rule.present is False:
        return 'empty'
    if rule.present is True:
        return 'present'
    if rule.equals is True:
        return 'yes'
    if rule.equals is False:
        return 'no'
    if rule.among is not None or rule.equals is not None:
        return 'is_not' if rule.negate else 'is'
    if rule.contains is not None:
        return 'contains'
    if rule.year is not None:
        return 'this_year' if rule.year == THIS_YEAR else 'year'
    if rule.within_days is not None:
        return 'last'
    if rule.at_least is not None and rule.at_most is not None:
        return 'between'
    if rule.at_least is not None:
        return 'at_least'
    if rule.at_most is not None:
        return 'at_most'
    if rule.after is not None and rule.before is not None:
        return 'between'
    if rule.after is not None:
        return 'after'
    if rule.before is not None:
        return 'before'
    return 'present'


# -------------------------------------------------------------- the run

def run_blockers(report: Report, rig_count: int) -> List[str]:
    """
    Everything that stops this report running, each as a sentence.

    Listed rather than one disabled button, so somebody looking at a Run
    they cannot press is told what to do about it.
    """
    out = []
    if not rig_count:
        out.append('Choose at least one rig.')
    if not report.columns:
        out.append('Add at least one column.')
    for link in report.links:
        why = link_problem(report, link)
        if why:
            out.append(f'The linked {THING.get(link.source, "record")}: '
                       f'{why}')
    why = split_problem(report)
    if why:
        out.append(f'The split: {why}')
    bad = column_problems(report)
    if bad:
        named = ', '.join(FIELDS[k].title if k in FIELDS else k for k in bad)
        many = len(bad)
        out.append(f'{many} column{"" if many == 1 else "s"} cannot be '
                   f'filled: {named}.')
    conditions = condition_problems(report)
    if conditions:
        many = len(conditions)
        out.append(f'{many} condition{"" if many == 1 else "s"} no longer '
                   f'appl{"ies" if many == 1 else "y"}.')
    return out


def tidied(report: Report) -> Report:
    """
    The report with everything that cannot be filled taken out.

    Offered as one button beside the list of problems, for after a big
    change -- switching what a row is leaves most columns stranded, and
    removing them one by one is a chore nobody needs.
    """
    from dataclasses import replace
    bad_columns = column_problems(report)
    bad_conditions = condition_problems(report)

    def kept(place, items):
        return tuple(r for at, r in enumerate(items)
                     if (place, at) not in bad_conditions)

    links = []
    for link in report.links:
        if link.per_part and link_problem(report, link):
            # Without a split to refer to, each part from its own record
            # goes, and the link stays a link -- one record, as by default.
            link = replace(link, per_part=False)
        if link_problem(report, link):
            continue
        links.append(replace(link, where=kept(on_link(link.source),
                                              link.where)))
    made = replace(report, links=tuple(links),
                   where=kept(ON_ROWS, report.where),
                   columns=tuple(k for k in report.columns
                                 if k not in bad_columns))
    if made.expand:
        if split_problem(made):
            made = replace(made, expand=None)
        else:
            made = replace(made, expand=replace(
                made.expand, where=kept(ON_PARTS, made.expand.where)))
    if made != report:
        return tidied(made)
    return made
