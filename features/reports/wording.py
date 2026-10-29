"""
A report read back as a sentence.

A definition is six fields and a tuple of filters, and shown as six fields
and a tuple of filters it is a database form -- the kind somebody fills in
once, gets a wrong answer from, and never opens again. Read back as

    One row per riser, with the latest assessment where the assessment
    status is Confirmed, split by line with a remaining life.

it is checkable by somebody who has never seen the builder. That is the
whole of the design: the builder writes this sentence a phrase at a time,
and the sentence is on screen the entire while.

The same words appear in the builder's menus, so choosing "the latest" and
reading "the latest" back are plainly the same act. Merit's values are
written as a person writes them -- Major, Ad hoc, Confirmed -- not as the
catalogue shouts them.
"""

import re
from typing import List, Sequence

from domain.report_fields import by_path
from domain.reporting import (PART_LISTS, PART_SOURCE, Narrow, Report,
                              pretty)

#: What one row is, in words. The key is the collection's name.
ONE_ROW = {
    'risers': 'riser',
    'assessments': 'assessment',
    'inspections': 'inspection',
    'operations': 'well',
    'library': 'library document',
    'bolts': 'bolt or insert',
    'bolt_inspections': 'bolt or insert inspection',
}

#: What a collection is called when something is linked to the rows.
ATTACHED = {
    'assessments': 'assessment',
    'inspections': 'inspection',
    'certificates': 'certificate',
    'operations': 'well',
    'bolt_inspections': 'inspection',
    'daily_reports': 'daily reading',
}

#: How a reduce reads. Written as the phrase it occupies in the sentence,
#: so the menu and the sentence cannot drift apart.
REDUCED = {
    'latest': 'the latest',
    'first': 'the first',
    'all': 'every',
    'exists': 'whether there is any',
    'count': 'how many',
}

#: What an expansion splits a row into.
SPLIT = {
    'anomalies': 'line',
    'recorded_anomalies': 'line with an anomaly',
    'welds': 'weld',
    'parts': 'part',
}

#: Field names as a sentence says them, where the field's own title is not
#: the word somebody would use.
PLAINLY = {
    'status_name': 'status',
    'present_riser_status_name': 'final condition',
    'assessed_date': 'assessed date',
    'inspection_type': 'inspection type',
    'remaining_life': 'remaining life',
    'created_by': 'inspector',
    'date': 'date',
    'type': 'type',
    'part': 'line',
}


def plainly(field: str, source: str = '') -> str:
    """
    A condition's field as the sentence says it.

    Looked up from the field's own title where it can be -- the title is
    what the column chooser and the condition editor show, so the sentence
    names it the same way -- with any unit in brackets left off: "the
    remaining life is at least 5", not "the remaining life (yrs)".
    """
    if field in PLAINLY:
        return PLAINLY[field]
    found = None
    if source:
        found = by_path(source, field)
        if found is None and field.startswith('riser.'):
            found = by_path('risers', field[len('riser.'):])
    if found is not None:
        return re.sub(r'\s*\(.*?\)', '', found.title).lower()
    return field.split('.')[-1].replace('_', ' ')


def _values(items) -> str:
    said = [pretty(v) if isinstance(v, str) else str(v) for v in items]
    if len(said) <= 1:
        return said[0] if said else ''
    return ', '.join(said[:-1]) + ' or ' + said[-1]


def _number(value: float) -> str:
    return f'{value:g}'


def span(days: int) -> str:
    named = {30: 'the last 30 days', 90: 'the last 90 days',
             182: 'the last 6 months', 365: 'the last 12 months',
             730: 'the last 2 years'}
    return named.get(days, f'the last {days} days')


def value_of(rule: Narrow) -> str:
    """The part of a condition after its field and operator, as shown."""
    if rule.present is not None:
        return ''
    if rule.equals is True or rule.equals is False:
        return ''
    if rule.among:
        return _values(rule.among)
    if rule.equals is not None:
        return _values([rule.equals])
    if rule.contains is not None:
        return f'"{rule.contains}"'
    if rule.at_least is not None and rule.at_most is not None:
        return f'{_number(rule.at_least)} and {_number(rule.at_most)}'
    if rule.at_least is not None:
        return _number(rule.at_least)
    if rule.at_most is not None:
        return _number(rule.at_most)
    if rule.year is not None:
        return '' if rule.year == 0 else str(rule.year)
    if rule.within_days is not None:
        return span(rule.within_days)[len('the last '):]
    if rule.after and rule.before:
        return f'{rule.after:%d %b %Y} and {rule.before:%d %b %Y}'
    if rule.after:
        return f'{rule.after:%d %b %Y}'
    if rule.before:
        return f'{rule.before:%d %b %Y}'
    return ''


def a_rule(rule: Narrow, source: str = '') -> str:
    """One filter, as a clause."""
    field = plainly(rule.field, source)
    no = 'not ' if rule.negate else ''
    if rule.present is True:
        return f'it has no {field}' if rule.negate else f'it has a {field}'
    if rule.present is False:
        return f'it has a {field}' if rule.negate else f'it has no {field}'
    if rule.equals is True or rule.equals is False:
        yes = rule.equals != rule.negate
        return f'the {field} is {"yes" if yes else "no"}'
    if rule.among:
        return f'the {field} is {no}{_values(rule.among)}'
    if rule.equals is not None:
        return f'the {field} is {no}{_values([rule.equals])}'
    if rule.contains is not None:
        verb = 'does not contain' if rule.negate else 'contains'
        return f'the {field} {verb} "{rule.contains}"'
    if rule.at_least is not None and rule.at_most is not None:
        return (f'the {field} is {no}between {_number(rule.at_least)} and '
                f'{_number(rule.at_most)}')
    if rule.at_least is not None:
        return f'the {field} is {no}at least {_number(rule.at_least)}'
    if rule.at_most is not None:
        return f'the {field} is {no}at most {_number(rule.at_most)}'
    if rule.year is not None:
        return f'the {field} is {no}this year' if rule.year == 0 \
            else f'the {field} is {no}in {rule.year}'
    if rule.within_days is not None:
        return f'the {field} is {no}in {span(rule.within_days)}'
    if rule.after and rule.before:
        return (f'the {field} is {no}between {rule.after:%d %b %Y} and '
                f'{rule.before:%d %b %Y}')
    if rule.after:
        return f'the {field} is {no}on or after {rule.after:%d %b %Y}'
    if rule.before:
        return f'the {field} is {no}on or before {rule.before:%d %b %Y}'
    return f'the {field} is anything'


def rules(items: Sequence[Narrow], source: str = '') -> str:
    said = conditions(items, source)
    if not said:
        return ''
    if len(said) == 1:
        return said[0]
    return ', '.join(said[:-1]) + ' and ' + said[-1]


def a_kept_part(rule: Narrow, source: str = '') -> str:
    """
    One filter on an expansion, which sits in a different part of the
    sentence and so wants different words.

    "split by line that it has a remaining life" is what the clause form
    gives; "split by line with a remaining life" is what somebody says.
    """
    field = plainly(rule.field, source)
    if rule.present is True and not rule.negate:
        return f'with a {field}'
    if rule.present is False and not rule.negate:
        return f'with no {field}'
    clause = a_rule(rule, source)
    return 'whose ' + clause[4:] if clause.startswith('the ') else clause


def kept(items: Sequence[Narrow], source: str = '') -> str:
    said = [a_kept_part(one, source) for one in items]
    if len(said) <= 1:
        return said[0] if said else ''
    return ', '.join(said[:-1]) + ' and ' + said[-1]


def part_source(report: Report) -> str:
    return PART_SOURCE.get(report.expand.over, '') if report.expand else ''


def plural(word: str) -> str:
    """
    More than one of a row word: "bolts or inserts", not "bolt or inserts".

    Every noun in these names is regular. Two nouns either side of "or"
    both take it; otherwise only the last word does, because the ones before
    it describe it -- "bolt or insert inspections".
    """
    parts = word.split(' ')
    if len(parts) >= 3 and parts[-2] == 'or':
        parts[-3] += 's'
    parts[-1] += 's'
    return ' '.join(parts)


def counted(many: int, word: str) -> str:
    """'1 riser', '4 bolts or inserts'."""
    return f'{many:,} {word if many == 1 else plural(word)}'


def a_part_rule(rule: Narrow, which: str) -> str:
    """
    A condition on a record's parts. `which` is "any" -- about any of them,
    "any line has a remaining life" -- or "that" -- about the row's own,
    "that line has a remaining life".
    """
    head, _, path = rule.field.partition('.')
    noun = {'welds': 'weld', 'parts': 'part'}.get(head, 'line')
    inner = Narrow(**{**vars(rule), 'field': path})
    clause = a_rule(inner, {'weld': 'welds', 'part': 'parts'}.get(
        noun, 'lines'))
    if clause.startswith('it has'):
        return f'{which} {noun} has' + clause[len('it has'):]
    if clause.startswith('the '):
        return f"{which} {noun}'s " + clause[len('the '):]
    return clause


def a_condition(rule: Narrow, source: str, own: bool = False) -> str:
    """
    A condition, as a clause, whichever kind it is. `own` is whether a
    condition on parts is about the row's own part (Attach.per_part).
    """
    if rule.field.split('.')[0] in PART_LISTS:
        return a_part_rule(rule, 'that' if own else 'any')
    return a_rule(rule, source)


def conditions(items: Sequence[Narrow], source: str,
               own: bool = False) -> List[str]:
    """
    The conditions as clauses, those on one list of parts said as one:
    "a part where the end is Box end and the grade is at least 4". That is
    how they are asked -- of one part together (reporting.all_hold) -- and
    two clauses each saying "any part" would read as two parts. With `own`
    they are about the row's own part, one clause each.
    """
    together: dict = {}
    for one in items:
        head = one.field.split('.')[0]
        if not own and head in PART_LISTS:
            together.setdefault(head, []).append(one)
    out, said = [], set()
    for one in items:
        head = one.field.split('.')[0]
        asked = together.get(head)
        if not asked or len(asked) == 1:
            out.append(a_condition(one, source, own))
        elif head not in said:
            said.add(head)
            noun = {'welds': 'weld', 'parts': 'part'}.get(head, 'line')
            inner = [a_rule(Narrow(**{**vars(rule), 'field':
                                      rule.field.partition('.')[2]}),
                            {'weld': 'welds', 'part': 'parts'}.get(
                                noun, 'lines'))
                     for rule in asked]
            # "one part's end is Box end and its grade is at least 4": the
            # first says which part, the rest say it of that one.
            inner = [(f"one {noun}'s " if at == 0 else 'its ') + said_[4:]
                     if said_.startswith('the ') else
                     (f'one {noun} has' if at == 0 else 'it has')
                     + said_[len('it has'):]
                     if said_.startswith('it has') else said_
                     for at, said_ in enumerate(inner)]
            out.append(', '.join(inner[:-1]) + ' and ' + inner[-1])
    return out


def a_link(link, row: str) -> str:
    """One linked collection, as the clause the sentence reads it in."""
    what = ATTACHED.get(link.source, link.source)
    how = REDUCED.get(link.reduce, link.reduce)
    if link.reduce in ('exists', 'count'):
        # "how many inspections"; "whether there is any inspection" stays.
        what = plural(what) if link.reduce == 'count' else what
    if link.source == 'certificates' and link.reduce == 'latest':
        # Merit holds one: "the latest certificate" suggests a choice.
        how = 'the current'
    said = f'{how} {what}'
    if link.where:
        clauses = conditions(link.where, link.source, link.per_part)
        said += ' where ' + (clauses[0] if len(clauses) == 1 else
                             ', '.join(clauses[:-1]) + ' and ' + clauses[-1])
    if link.required:
        said += f' (leaving out {plural(row)} with none)'
    return said


def brief(report: Report) -> str:
    """
    A report in a few words, for the list beside the builder: "Riser rows
    · each line · assessment + inspection · 12 columns". The sentence says
    it whole; two lines of it cut off mid-clause said nothing either way.
    """
    bits = [f'{ONE_ROW.get(report.spine, report.spine).capitalize()} rows']
    if report.expand:
        bits.append(f'each {SPLIT.get(report.expand.over, report.expand.over)}')
    if report.links:
        bits.append(' + '.join(ATTACHED.get(link.source, link.source)
                               for link in report.links))
    many = len(report.columns)
    bits.append(f'{many} column{"" if many == 1 else "s"}')
    return ' · '.join(bits)


def sentence(report: Report) -> str:
    """
    The whole definition, in one line somebody can check.

    The split comes last -- "..., split by line" -- unless a link has a
    condition on "this line", which needs the rows to be lines before it
    means anything: then the split is said first, as it is done.
    """
    row = ONE_ROW.get(report.spine, report.spine)
    said = f'One row per {row}'

    if report.whole_fleet and report.spine == 'risers':
        said += ', scrapped and not-in-programme joints included'

    if report.where:
        said += f' where {rules(report.where, report.spine)}'

    split = ''
    if report.expand:
        piece = SPLIT.get(report.expand.over, report.expand.over)
        split = f', split by {piece}'
        if report.expand.where:
            split += f' {kept(report.expand.where, part_source(report))}'
    first = bool(split) and any(link.per_part for link in report.links)
    if first:
        said += split

    for at, link in enumerate(report.links):
        # "each line with the latest assessment where ... that line has a
        # remaining life": the record is chosen per line, and said so.
        per_line = first and link.per_part
        joint = ', with ' if at == 0 else ', and '
        if per_line:
            each = {'welds': 'each weld', 'parts': 'each part'}.get(
                report.expand.over, 'each line')
            joint = f', {each} with ' if at == 0 else f', and {each} with '
        said += joint + a_link(link, row)

    if split and not first:
        said += split
    return said + '.'


def summary(report: Report) -> str:
    """The shortest true thing: what it is about and how wide it is."""
    row = ONE_ROW.get(report.spine, report.spine)
    many = len(report.columns)
    wide = f'{many} column{"" if many == 1 else "s"}'
    if report.expand:
        piece = SPLIT.get(report.expand.over, report.expand.over)
        return f'a row per {row} per {piece}, {wide}'
    return f'a row per {row}, {wide}'
