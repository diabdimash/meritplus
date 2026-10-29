"""
The condition dialog: one condition, asked in the terms of its field.

A value from one of Merit's lists is ticked from that list, a date is a
span, a year or a range, a number a bound. Nothing enumerable is typed, so
nothing can be misspelt into a condition that quietly matches no row.
"""

from datetime import datetime
from html import escape
from typing import Callable, Dict, List, Optional

from nicegui import ui

from domain import reporting
from domain.reporting import CHOICE, DATE, NUMBER, Report
from features.reports import changes, rules, wording
from features.reports.bits import option_item
from features.reports.edits import conditions_in, with_rule
from features.reports.pagestate import PageState
from features.reports.preview import part_source
from features.reports.rules import ON_PARTS, ON_ROWS, Option


#: A choice list longer than this gets a box to find a value in.
FIND_FROM = 8


def edit(state: PageState, place: str, at: Optional[int] = None,
         starting_on: str = ''):
    """
    One condition, asked in the terms of the field it is on.

    A value from one of Merit's lists is ticked from that list; a date is
    this year, a span back from today, a year from a list, or a range; a
    number is a bound. Nothing enumerable is typed, so nothing can be
    misspelt into a condition that quietly matches no row.

    A condition on a line's field is just that. Whether it is about any of
    a joint's lines or each line's own is the link's to say -- "taking all
    lines from one assessment", or "each line from its own" -- once for
    all its conditions, not condition by condition.
    """
    report = state.chosen
    fields = rules.condition_fields(report, place)
    if not fields:
        return
    items = conditions_in(report, place)
    rule = items[at] if at is not None and at < len(items) else None
    wanted = rule.field if rule else starting_on
    first = next((c for c in fields if wanted and c.path == wanted), None) \
        or next((c for c in fields if c.option.enabled), fields[0])

    held: Dict = {'field': first, 'op': '', 'values': set(), 'text': '',
                  'low': None, 'high': None, 'year': rules.years()[0],
                  'days': 365, 'start': '', 'end': '', 'find': ''}
    if rule is not None:
        held['op'] = rules.operator_of(rule, first.field)
        held['values'] = set(rule.among or (
            (rule.equals,) if isinstance(rule.equals, str) else ()))
        held['text'] = rule.contains or ''
        held['low'] = rule.at_least
        held['high'] = rule.at_most
        if rule.year and rule.year != reporting.THIS_YEAR:
            held['year'] = rule.year
        held['days'] = rule.within_days or 365
        held['start'] = f'{rule.after:%Y-%m-%d}' if rule.after else ''
        held['end'] = f'{rule.before:%Y-%m-%d}' if rule.before else ''
        if first.field.kind == reporting.TEXT and rule.among:
            held['text'] = str(rule.among[0])
    if not held['op']:
        held['op'] = rules.operator_options(first.field)[0].value

    source = rules.linked_source(place)
    where = {ON_ROWS: f'Only '
                      f'{wording.plural(wording.ONE_ROW.get(report.spine, "row"))}'
                      f' where',
             ON_PARTS: 'Only lines where' if part_source(report) == 'lines'
             else 'Only parts where'}.get(
        place, f'Only '
               f'{wording.plural(wording.ATTACHED.get(source, "record"))} where')

    with state.dialogs, ui.dialog() as dialog, \
            ui.card().classes('rp-dlg'):
        ui.html(f'<div class="rp-dlg-title">{escape(where)}</div>')
        # Gone once closed, so dialogs do not pile up in the page.
        dialog.on('hide', dialog.delete)
        body = ui.element('div').classes('rp-form')
        with ui.element('div').classes('rp-dlg-foot'):
            error = ui.html('', tag='span').classes('rp-dlg-err')
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps dense').classes('rp-quiet-btn')
            ui.button('Apply', on_click=lambda: _apply_condition(
                state, place, at, held, dialog, error)) \
                .props('unelevated no-caps dense').classes('rp-small-btn')

    def draw():
        body.clear()
        error.set_content('')
        chosen = held['field']
        with body:
            ui.html('<label class="rp-form-label">Field</label>')
            with ui.button(_field_title(chosen, report)) \
                    .props('flat no-caps dense aria-haspopup=menu '
                           'icon-right=unfold_more') \
                    .classes('rp-select'):
                with ui.menu().props('max-height=360px').classes('rp-menu'):
                    _field_menu(fields, report, chosen.path, pick_field)
            if chosen.field.about:
                ui.html('<span></span>')
                ui.html(f'<div class="rp-quiet">{escape(chosen.field.about)}'
                        f'</div>')

            ui.html('<label class="rp-form-label">Condition</label>')
            operators = {o.value: o.label
                         for o in rules.operator_options(chosen.field)}
            if held['op'] not in operators:
                held['op'] = next(iter(operators))
            ui.select(operators, value=held['op'],
                      on_change=lambda e: pick_op(e.value)) \
                .props('outlined dense options-dense hide-bottom-space '
                       'aria-label=Condition').classes('rp-form-input')
            _condition_value(held, report)

    def pick_field(path: str):
        held['field'] = next(c for c in fields if c.path == path)
        held['values'] = set()
        held['find'] = ''
        held['op'] = rules.operator_options(held['field'].field)[0].value
        draw()

    def pick_op(value: str):
        if value != held['op']:
            held['op'] = value
            draw()

    draw()
    dialog.open()


def _field_title(one, report: Report) -> str:
    if one.path.startswith('riser.') and report.spine != 'risers':
        return f'Riser: {one.option.label}'
    return one.option.label


def _field_menu(fields, report: Report, current: str,
                on_pick: Callable[[str], None]):
    """
    The fields a condition can be on: the ones it can, then the ones it
    cannot under each reason, said once. Fifteen greyed fields each saying
    "only on the detail" is a wall; one heading saying it is not. Each says
    what it is on hover.
    """
    for one in fields:
        if one.option.enabled:
            option_item(Option(one.path, _field_title(one, report)),
                        one.path == current, on_pick, tip=one.field.about)
    reasons: Dict[str, List] = {}
    for one in fields:
        if not one.option.enabled:
            reasons.setdefault(one.option.why, []).append(one)
    for why, theirs in reasons.items():
        ui.separator()
        ui.html(f'<div class="rp-menu-note">{escape(why)}</div>')
        for one in theirs:
            option_item(Option(one.path, _field_title(one, report), False),
                        False, on_pick, tip=one.field.about)


def _condition_value(held: Dict, report: Report):
    field = held['field'].field
    op = held['op']
    if op in ('empty', 'present', 'yes', 'no'):
        return
    if op == 'this_year':
        ui.html('<span></span>')
        ui.html('<div class="rp-quiet">Moves on by itself each January.'
                '</div>')
        return
    label = {'is': 'Values', 'is_not': 'Values', 'last': 'Within',
             'year': 'Year', 'between': 'Between', 'after': 'Date',
             'before': 'Date', 'at_least': 'Value', 'at_most': 'Value',
             'contains': 'Text'}.get(op, 'Value')
    ui.html(f'<label class="rp-form-label top">{label}</label>')
    with ui.element('div').classes('rp-form-value'):
        if field.kind == CHOICE and op in ('is', 'is_not'):
            _checklist(held, field, report)
        elif op == 'last':
            ui.select({days: text.capitalize() for days, text
                       in rules.SPANS}, value=held['days'],
                      on_change=lambda e: held.update(days=e.value)) \
                .props('outlined dense options-dense hide-bottom-space') \
                .classes('rp-form-input')
        elif op == 'year':
            ui.select(rules.years(), value=held['year'],
                      on_change=lambda e: held.update(year=e.value)) \
                .props('outlined dense options-dense hide-bottom-space') \
                .classes('rp-form-input narrow')
        elif field.kind == DATE:
            with ui.element('div').classes('rp-pair'):
                if op in ('between', 'after'):
                    ui.input(value=held['start'],
                             on_change=lambda e: held.update(start=e.value)) \
                        .props('outlined dense type=date hide-bottom-space '
                               'aria-label=From').classes('rp-form-input')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('between', 'before'):
                    ui.input(value=held['end'],
                             on_change=lambda e: held.update(end=e.value)) \
                        .props('outlined dense type=date hide-bottom-space '
                               'aria-label=To').classes('rp-form-input')
        elif field.kind == NUMBER:
            with ui.element('div').classes('rp-pair'):
                if op in ('at_least', 'between'):
                    ui.number(value=held['low'],
                              on_change=lambda e: held.update(low=e.value)) \
                        .props('outlined dense hide-bottom-space '
                               'aria-label=From').classes('rp-form-input')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('at_most', 'between'):
                    ui.number(value=held['high'],
                              on_change=lambda e: held.update(high=e.value)) \
                        .props('outlined dense hide-bottom-space '
                               'aria-label=To').classes('rp-form-input')
        else:
            ui.input(value=held['text'],
                     on_change=lambda e: held.update(text=e.value or '')) \
                .props('outlined dense hide-bottom-space aria-label=Text') \
                .classes('rp-form-input')
            ui.html('<div class="rp-quiet">Matched whatever its capitals.'
                    '</div>')


def _checklist(held: Dict, field, report: Report):
    """
    Merit's own values for a field, ticked like a spreadsheet's filter.

    A box to find one in when the list is long -- a manufacturer's models
    run to dozens -- and the values Merit's search leaves out shown greyed,
    with why, rather than missing.
    """
    values = rules.values_for(field, report)
    find = None
    if len(values) > FIND_FROM:
        find = ui.input(placeholder='Find a value', value=held['find']) \
            .props('outlined dense clearable hide-bottom-space '
                   'aria-label="Find a value"').classes('rp-form-input') \
            .style('margin-bottom: 6px;')
    box = ui.element('div').classes('rp-checks')

    def draw():
        box.clear()
        wanted = (held['find'] or '').strip().casefold()
        with box:
            for option in values:
                if wanted and wanted not in option.label.casefold():
                    continue
                on = any(option.value.casefold() == str(v).casefold()
                         for v in held['values'])
                tick = ui.checkbox(option.label, value=on,
                                   on_change=lambda e, o=option: pick(
                                       o.value, e.value)) \
                    .props('dense size=xs').classes('rp-check')
                if not option.enabled:
                    tick.props('disable')
                    tick.tooltip(option.why)

    def pick(value: str, on: bool):
        same = {v for v in held['values']
                if str(v).casefold() == value.casefold()}
        held['values'] -= same
        if on:
            held['values'].add(value)

    if find is not None:
        find.on_value_change(lambda e: (held.update(find=e.value or ''),
                                        draw()))
    draw()
    off = [o for o in values if not o.enabled]
    if off:
        ui.html(f'<div class="rp-quiet">{escape(off[0].why)}</div>')
    ui.html('<div class="rp-quiet">From Merit\'s own list. Tick several '
            'for any of them.</div>')


def _apply_condition(state: PageState, place: str, at: Optional[int],
                     held: Dict, dialog, error):
    report = state.chosen

    def when(text: str) -> Optional[datetime]:
        return datetime.fromisoformat(text) if text else None

    try:
        rule = rules.rule_for(
            held['field'].path, held['op'],
            values=sorted(held['values']), text=held['text'],
            low=held['low'], high=held['high'], year=held['year'],
            days=held['days'], start=when(held['start']),
            end=when(held['end']))
    except ValueError as exc:
        error.set_content(escape(str(exc)))
        return
    dialog.close()
    changes.change(state, with_rule(report, place, at, rule))
