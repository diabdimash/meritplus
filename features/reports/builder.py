"""
What the report is, as a line per choice: One row per [riser] / with [the
latest] [assessment] / where [Status is Confirmed] / split into [each
line]. The highlighted words are the controls.

Every choice depends on the ones above it, and rules.py says what each step
allows: an option that does not fit is drawn greyed with the reason beside
it, and a change that strands something already chosen marks it in red.
"""

from dataclasses import replace
from html import escape

from nicegui import ui

from domain import reporting
from domain.reporting import Attach, Narrow, Report
from features.reports import changes, condition, gather, rules, wording
from features.reports.bits import (add_menu, alive, attrs, remove_button,
                                   token, why)
from features.reports.edits import (conditions_in, linked, per_parted, reduced,
                                    relinked, required, split, unlinked,
                                    with_rule, without_rule)
from features.reports.pagestate import PageState, current_result, is_locked
from features.reports.rules import ON_PARTS, ON_ROWS, on_link


def draw(state: PageState):
    spot = state.builder
    if not alive(spot):
        return
    spot.clear()
    report = state.chosen
    if report is None or state.view != 'edit':
        return
    with spot:
        # A template says so in the bar above, with Copy to edit beside it.
        if current_result(state) is not None and not state.editing:
            _draw_fold(state, report)
            return
        with ui.element('section').classes('rp-card') \
                .props('aria-labelledby="what-h" data-tour=rp-builder'):
            with ui.element('div').classes('rp-card-head ruled'):
                ui.html('<h2 id="what-h" class="rp-h">What the report is</h2>')
                ui.html('<span class="rp-note">Greyed choices say why '
                        'not.</span>')
            # The split is drawn above the links where one of them picks a
            # record per line: "that line" needs the rows to be lines, and
            # the builder reads top to bottom in the order it is done, as
            # the sentence does.
            split_first = bool(report.expand) and any(
                link.per_part for link in report.links)
            with ui.element('div').classes('rp-clauses'):
                _clause_spine(state, report)
                _clause_conditions(state, report, ON_ROWS)
                if split_first:
                    _clause_split(state, report)
                    _clause_conditions(state, report, ON_PARTS)
                for at, link in enumerate(report.links):
                    _clause_link(state, report, link, first=at == 0)
                _clause_add_link(state, report)
                if not split_first:
                    _clause_split(state, report)
                    if report.expand:
                        _clause_conditions(state, report, ON_PARTS)


def _draw_fold(state: PageState, report: Report):
    """After a run: what was asked, in one line, with the way back in."""
    with ui.element('section').classes('rp-card rp-fold'):
        ui.html('<span class="rp-h">The report</span>') \
            .style('flex: 0 0 auto;')
        ui.html(f'<span>{escape(wording.sentence(report))}</span>') \
            .classes('rp-fold-says')
        if not is_locked(state):
            ui.button('Edit', icon='edit',
                      on_click=lambda: edit_again(state)) \
                .props('flat no-caps dense').classes('rp-quiet-btn')


def edit_again(state: PageState):
    state.editing = True
    draw(state)


def _clause(join: str, *, sub: bool = False, bad: bool = False,
            tour: str = ''):
    """
    One line of the definition: the joining word, the controls, a remove.
    `tour` names the line for the page's guided tour (tour.py).
    """
    row = ui.element('div').classes(
        f'rp-clause{" sub" if sub else ""}{" bad" if bad else ""}')
    if tour:
        row.props(f'data-tour={tour}')
    with row:
        ui.html(f'<span class="rp-join">{escape(join)}</span>')
        what = ui.element('div').classes('rp-what')
        end = ui.element('div').classes('rp-end')
    return what, end


def _hint(text: str):
    if text:
        ui.html(f'<span class="rp-hint">{escape(text)}</span>')


def _clause_spine(state: PageState, report: Report):
    what, _ = _clause('One row per', tour='rp-spine')
    locked = is_locked(state)
    options = rules.spine_options()
    current = next((o for o in options if o.value == report.spine), None)
    with what:
        token(current.label if current else report.spine, options,
              report.spine, lambda v: changes.change(state, replace(
                   report, spine=v)),
              'What one row is', locked)
        if report.spine == 'risers':
            ui.checkbox('include scrapped and not-in-programme',
                        value=report.whole_fleet,
                        on_change=lambda e: changes.change(state, replace(
                            report, whole_fleet=bool(e.value)))) \
                .props('dense size=xs' + (' disable' if locked else '')) \
                .classes('rp-tick-box')


def _clause_link(state: PageState, report: Report, link: Attach, first: bool):
    locked = is_locked(state)
    problem = rules.link_problem(report, link)
    what, end = _clause('with' if first else 'and', bad=bool(problem),
                        tour='rp-link')
    reduces = rules.reduce_options(report, link.source)
    with what:
        token(next((o.label for o in reduces if o.value == link.reduce),
                   wording.REDUCED.get(link.reduce, link.reduce)),
              reduces, link.reduce,
              lambda v: changes.change(state,
                                       reduced(report, link.source, v)),
              'Which of them', locked)
        token(wording.ATTACHED.get(link.source, link.source),
              rules.link_options(report, current=link.source), link.source,
              lambda v: changes.change(state,
                                       relinked(report, link.source, v)),
              'Linked record', locked, bad=bool(problem))
        if problem:
            why(problem)
        elif link.source == 'certificates':
            _hint('one read per riser')
        elif link.per_part:
            _hint(f'read {"oldest" if link.reduce == "first" else "newest"} '
                  f'first, up to {gather.MOST_PER_JOINT} a joint')
        elif gather.detail_rules(link):
            # A condition only the detail answers: read until one passes.
            _hint(f'by {rules.BY.get(link.source, "date")}, read '
                  + ('newest' if link.reduce == 'latest' else 'oldest')
                  + f' first until one passes, up to '
                    f'{gather.MOST_PER_JOINT} a joint'
                  if link.reduce in ('latest', 'first') else
                  'each one read to check its conditions')
        elif link.source == 'operations':
            _hint("on the riser's rig"
                  + (', by latch date' if link.keeps_record
                     and not link.multiplies else ''))
        elif link.reduce in ('latest', 'first'):
            _hint(f'by {rules.BY.get(link.source, "date")}')
    if not locked:
        with end:
            remove_button(f'Remove the linked '
                          f'{wording.ATTACHED.get(link.source, "record")}',
                          lambda: changes.change(
                              state, unlinked(report, link.source)))
    _clause_parts(state, report, link)
    _clause_conditions(state, report, on_link(link.source))
    _clause_required(state, report, link)


def _clause_parts(state: PageState, report: Report, link: Attach):
    """
    Where the rows are split into this record's parts: whether they all
    come from one record -- the default -- or each from its own. One flag
    for the link, so every condition on a part means the same thing.
    """
    if not report.expand or report.expand.over not in reporting.PART_LISTS \
            or report.expand.carried_by(report) != f'link.{link.source}':
        return
    options = rules.per_part_options(report, link)
    current = options[1] if link.per_part else options[0]
    one, many = rules.part_words(report)
    what, _ = _clause('taking', sub=True)
    with what:
        token(current.label, options, current.value,
              lambda v: changes.change(state, per_parted(report, link.source,
                                                         v == 'own')),
              f'Where the {many} come from', is_locked(state))
        if link.per_part:
            _hint(f'{many} can come from different '
                  f'{wording.plural(wording.ATTACHED.get(link.source, "record"))}'
                  f' — the Assessed Date column shows which')
        else:
            _hint('one date for the whole joint')


def _clause_required(state: PageState, report: Report, link: Attach):
    what, _ = _clause('', sub=True)
    row = wording.ONE_ROW.get(report.spine, report.spine)
    thing = wording.ATTACHED.get(link.source, 'record')
    with what:
        ui.checkbox(f'leave out {wording.plural(row)} with no {thing}'
                    + (' that matches' if link.where else ''),
                    value=link.required,
                    on_change=lambda e: changes.change(state, required(
                        report, link.source, bool(e.value)))) \
            .props('dense size=xs'
                   + (' disable' if is_locked(state) else '')) \
            .classes('rp-tick-box')


def _clause_add_link(state: PageState, report: Report):
    options = rules.link_options(report)
    if not options:
        return
    enabled = [o for o in options if o.enabled]
    if report.links and not enabled:
        return
    what, _ = _clause('with' if not report.links else 'and', tour='rp-link')
    with what:
        add_menu('Link a record' if not report.links
                 else 'Link another record', options, None,
                 lambda v: changes.change(state, linked(report, v)),
                 is_locked(state) or not enabled)
        if not enabled:
            why(options[0].why, quiet=True)
        elif not report.links:
            _hint('optional — its latest, every one, or a count of them')


def _clause_split(state: PageState, report: Report):
    locked = is_locked(state)
    problem = rules.split_problem(report)
    options = rules.split_options(report)
    if not options and not report.expand:
        return
    what, end = _clause('split into', bad=bool(problem), tour='rp-split')
    with what:
        if report.expand:
            current = next((o for o in options
                            if o.value == report.expand.over), None)
            token(current.label if current else report.expand.over,
                  options, report.expand.over,
                  lambda v: changes.change(state, split(report, v)),
                  'Split into', locked, bad=bool(problem))
            if problem:
                why(problem)
            elif current:
                _hint(current.hint)
        else:
            enabled = [o for o in options if o.enabled]
            add_menu('Split rows', options, None,
                     lambda v: changes.change(state, split(report, v)),
                     locked or not enabled)
            if not enabled:
                why(options[0].why, quiet=True)
            else:
                said = [o.label.removeprefix('each ') for o in enabled
                        if o.value != 'recorded_anomalies']
                _hint('optional — a row per ' + ' or '.join(said))
    if report.expand and not locked:
        with end:
            remove_button('Stop splitting rows',
                          lambda: changes.change(state, split(report, '')))


def _clause_conditions(state: PageState, report: Report, place: str):
    locked = is_locked(state)
    items = conditions_in(report, place)
    problems = rules.condition_problems(report)
    sub = place != ON_ROWS
    join = {ON_ROWS: 'where', ON_PARTS: 'keeping'}.get(place, 'where')
    bad = any((place, at) in problems for at in range(len(items)))
    choosable = [c for c in rules.condition_fields(report, place)
                 if c.option.enabled]
    if sub and not items and (locked or not choosable):
        return
    what, _ = _clause(join, sub=sub, bad=bad,
                      tour='rp-where' if place == ON_ROWS else '')
    with what:
        for at, rule in enumerate(items):
            _condition_chip(state, report, place, at, rule,
                            problems.get((place, at), ''), locked)
        if not locked and choosable:
            ui.button('Condition', icon='add',
                      on_click=lambda: condition.edit(state, place)) \
                .props('flat no-caps dense').classes('rp-add')
        if not items:
            row = wording.ONE_ROW.get(report.spine, report.spine)
            source = rules.linked_source(place)
            _hint({ON_ROWS: f'optional — only the {wording.plural(row)} that match',
                   ON_PARTS: 'optional — which of them get a row'}.get(
                place, f'optional — which '
                       f'{wording.plural(wording.ATTACHED.get(source, "record"))}'
                       f' count'))


def _condition_chip(state: PageState, report: Report, place: str, at: int,
                    rule: Narrow, problem: str, locked: bool):
    found = rules.field_for(report, place, rule.field)
    title = found.title if found else wording.plainly(rule.field)
    if rule.field.startswith('riser.') and report.spine != 'risers':
        title = f'Riser {title.lower()}'
    operator = rules.operator_of(rule, found)
    words = dict(rules.OPERATORS.get(found.kind if found else '', ())) \
        or dict(rules.OPERATORS[reporting.TEXT])
    op = words.get(operator, operator)
    clause = wording.a_rule(rule, _source_for(report, place))
    # Several values ticked are several pills, each with its own remove:
    # taking Annual out of "Major or Annual" should not mean deleting the
    # condition and making it again.
    values = list(rule.among) if rule.among and len(rule.among) > 1 else []
    value = '' if values else wording.value_of(rule)
    group = ui.element('div').classes(
        f'rp-cond{" bad" if problem else ""}{" locked" if locked else ""}') \
        .props('role=group')
    attrs(group, aria_label=f'Condition: {clause}')
    with group:
        body = ui.element('button').classes('rp-cond-body') \
            .props('type=button')
        attrs(body, aria_label=f'Change condition: {clause}')
        if not locked:
            body.on('click', lambda: condition.edit(state, place, at))
        with body:
            ui.html(f'<span class="rp-cond-field">{escape(title)}</span> '
                    f'<span class="rp-cond-op">{escape(op)}</span> '
                    + (f'<span class="rp-cond-val">{escape(value)}</span>'
                       if value else ''), tag='span')
            if found is not None and found.about:
                ui.tooltip(found.about).props('max-width=320px')
        for one in values:
            with ui.element('span').classes('rp-cond-pill'):
                ui.html(escape(reporting.pretty(one)
                               if isinstance(one, str) else str(one)),
                        tag='span')
                if not locked:
                    rest = tuple(v for v in rule.among if v != one)
                    pill_x = ui.element('button').classes('rp-pill-x') \
                        .props('type=button')
                    attrs(pill_x, aria_label=f'Remove {one} from this '
                                              f'condition')
                    pill_x.on('click', lambda rest=rest: changes.change(
                        state, with_rule(report, place, at,
                                         replace(rule, among=rest))))
                    with pill_x:
                        ui.icon('close')
        if not locked:
            x = ui.element('button').classes('rp-cond-x') \
                .props('type=button')
            attrs(x, aria_label=f'Remove condition: {clause}')
            x.on('click', lambda: changes.change(
                state, without_rule(report, place, at)))
            with x:
                ui.icon('close')
            x.tooltip('Remove the whole condition')
        if problem:
            ui.tooltip(problem)
    if problem:
        why(problem)


def _source_for(report: Report, place: str) -> str:
    if place == ON_ROWS:
        return report.spine
    if place == ON_PARTS:
        return wording.part_source(report)
    return rules.linked_source(place)
