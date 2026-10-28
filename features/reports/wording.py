"""
A report read back as a sentence.

A definition is six fields and a tuple of filters, and shown as six fields
and a tuple of filters it is a database form -- the kind somebody fills in
once, gets a wrong answer from, and never opens again. Read back as

    One row per riser, with the latest assessment where the status is
    Confirmed, split by line.

it is checkable by somebody who has never seen the builder. That is the
whole of the design: the builder writes this sentence a phrase at a time,
and the sentence is on screen the entire while.

The same words appear in the builder's dropdowns, so choosing "the latest"
and reading "the latest" back are plainly the same act.
"""

from typing import Dict, List, Optional, Sequence

from domain.reporting import Attach, Expand, Narrow, Report

#: What one row is, in words. The key is the collection's name.
ONE_ROW = {
    'risers': 'riser',
    'assessments': 'assessment',
    'inspections': 'inspection',
    'operations': 'well',
}

#: What a collection is called when something is hung off the spine.
ATTACHED = {
    'assessments': 'assessment',
    'inspections': 'inspection',
    'daily_reports': 'daily report',
}

#: How a reduce reads. Written as the phrase it occupies in the sentence,
#: so the dropdown and the sentence cannot drift apart.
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
    'sub_components': 'part',
    'daily_reports': 'day',
}

#: Field names as a sentence says them, where the attribute is not already
#: the word somebody would use.
PLAINLY = {
    'status_name': 'status',
    'present_riser_status_name': 'final condition',
    'riser_state_name': 'state',
    'assessed_date': 'assessed date',
    'inspection_type': 'inspection type',
    'remaining_life': 'remaining life',
    'created_by': 'inspector',
    'date': 'date',
    'type': 'type',
}


def plainly(field: str) -> str:
    return PLAINLY.get(field, field.replace('_', ' '))


def a_rule(rule: Narrow) -> str:
    """One filter, as a clause."""
    field = plainly(rule.field)
    if rule.year is not None:
        return f'the {field} is this year' if rule.year == 0 \
            else f'the {field} is in {rule.year}'
    if rule.present is True:
        return f'it has a {field}'
    if rule.present is False:
        return f'it has no {field}'
    if rule.among:
        return f'the {field} is one of ' + ', '.join(str(o) for o in rule.among)
    if rule.equals is not None:
        return f'the {field} is {rule.equals}'
    if rule.after and rule.before:
        return (f'the {field} is between {rule.after:%d %b %Y} and '
                f'{rule.before:%d %b %Y}')
    if rule.after:
        return f'the {field} is after {rule.after:%d %b %Y}'
    if rule.before:
        return f'the {field} is before {rule.before:%d %b %Y}'
    return f'the {field} is anything'


def rules(items: Sequence[Narrow]) -> str:
    said = [a_rule(one) for one in items]
    if not said:
        return ''
    if len(said) == 1:
        return said[0]
    return ', '.join(said[:-1]) + ' and ' + said[-1]


def a_kept_part(rule: Narrow) -> str:
    """
    One filter on an expansion, which sits in a different part of the
    sentence and so wants different words.

    "split by line that it has a remaining life" is what the clause form
    gives; "split by line with a remaining life" is what somebody says.
    """
    field = plainly(rule.field)
    if rule.present is True:
        return f'with a {field}'
    if rule.present is False:
        return f'with no {field}'
    if rule.equals is not None:
        return f'whose {field} is {rule.equals}'
    return a_rule(rule)


def kept(items: Sequence[Narrow]) -> str:
    said = [a_kept_part(one) for one in items]
    if len(said) <= 1:
        return said[0] if said else ''
    return ', '.join(said[:-1]) + ' and ' + said[-1]


def sentence(report: Report) -> str:
    """The whole definition, in one line somebody can check."""
    row = ONE_ROW.get(report.spine, report.spine)
    said = f'One row per {row}'

    if report.where:
        said += f' where {rules(report.where)}'

    if report.attach:
        what = ATTACHED.get(report.attach.source, report.attach.source)
        how = REDUCED.get(report.attach.reduce, report.attach.reduce)
        said += f', with {how} {what}'
        if report.attach.where:
            said += f' where {rules(report.attach.where)}'

    if report.expand:
        piece = SPLIT.get(report.expand.over, report.expand.over)
        said += f', split by {piece}'
        if report.expand.where:
            said += f' {kept(report.expand.where)}'

    if report.attach and not report.keep_all:
        said += ', leaving out the ones with none'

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


def reads_as(report: Report, titles: Sequence[str]) -> List[str]:
    """
    The sentence broken into the phrases the builder edits.

    Returned as a list so the page can lay each beside the control that
    changes it, which is what keeps the two from saying different things.
    """
    out = [f'One row per {ONE_ROW.get(report.spine, report.spine)}']
    if report.where:
        out.append(f'where {rules(report.where)}')
    if report.attach:
        what = ATTACHED.get(report.attach.source, report.attach.source)
        how = REDUCED.get(report.attach.reduce, report.attach.reduce)
        clause = f'with {how} {what}'
        if report.attach.where:
            clause += f' where {rules(report.attach.where)}'
        out.append(clause)
    if report.expand:
        piece = SPLIT.get(report.expand.over, report.expand.over)
        out.append(f'split by {piece}'
                   + (f' {kept(report.expand.where)}'
                      if report.expand.where else ''))
    out.append('showing ' + ', '.join(titles) if titles
               else 'showing nothing yet')
    return out
